# -*- coding: utf-8 -*-
import asyncio
import time
import sys
import os

# 将当前脚本的父目录添加到 Python 搜索路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import pyautogui
from src.spider import get_douyin_stream_data

import os
import json

CONFIG_FILE = "config.json"

# 读取配置文件
if os.path.exists(CONFIG_FILE):
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        config = json.load(f)
        douyin_url = config.get("douyin_url", "")
        check_interval = config.get("check_interval", 30)
        max_offline_checks = config.get("max_offline_checks", 5)
else:
    douyin_url = input("请输入抖音直播间链接: ")
    check_interval = int(input("请输入检测间隔（秒）: "))
    max_offline_checks = int(input("请输入连续几次检测到下播后执行操作: "))
    config = {
        "douyin_url": douyin_url,
        "check_interval": check_interval,
        "max_offline_checks": max_offline_checks
    }
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=4)
        print("配置已保存到 config.json 文件。")


async def monitor_douyin_stream(url: str, check_interval: int, max_offline_checks: int):
    """
    循环监控抖音主播是否开播
    :param url: 抖音直播间链接
    :param check_interval: 检测间隔（秒）
    :param max_offline_checks: 连续几次检测到下播后执行操作
    """
    offline_count = 0

    while True:
        import logging
        from datetime import datetime

        # 配置日志记录
        logging.basicConfig(filename="logs/stream_monitor.log", level=logging.INFO, format="%(asctime)s - %(message)s")

        try:
            stream_data = await get_douyin_stream_data(url=url)
            current_time = datetime.now().strftime("%H-%M-%S")
            if stream_data.get('status') == 2:  # 状态为2表示正在直播
                message = f"[{current_time}] 主播 {stream_data['anchor_name']} 正在直播"
                print(message)
                logging.info(message)
                offline_count = 0  # 重置下播计数器
            elif stream_data.get('status') == 3:  # 状态为3表示暂停直播
                message = f"[{current_time}] 主播 {stream_data['anchor_name']} 暂停直播"
                print(message)
                logging.info(message)
                offline_count = 0  # 重置下播计数器
            else:
                message = f"[{current_time}] 主播 {stream_data['anchor_name']} 未开播"
                print(message)
                logging.info(message)
                offline_count += 1

                if offline_count >= max_offline_checks:
                    message = f"[{current_time}] 主播已连续 {max_offline_checks} 次未开播，执行操作"
                    print(message)
                    logging.info(message)
                    break

        except Exception as e:
            message = f"[{current_time}] 检查直播状态时出错: {e}"
            print(message)
            logging.error(message)

        print(f"等待 {check_interval} 秒后进行下一次检测...")
        time.sleep(check_interval)

if __name__ == "__main__":
    asyncio.run(monitor_douyin_stream(douyin_url, check_interval, max_offline_checks))
    print("\n程序已结束，按任意键退出...")
    input()  # 等待用户按键，防止窗口立即关闭