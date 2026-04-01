#!/usr/bin/env python3
"""
PC客户端 - 通过局域网控制树莓派机械臂小车
========================================
功能：
1. 连接树莓派TCP服务器
2. 键盘事件在PC端解析，发送指令到树莓派
3. 支持WASD控制移动，Q/E旋转

使用方法：
1. 先在树莓派上运行: python3 raspberry_pi_server.py
2. 在PC上运行: python pc_client.py <树莓派IP地址>

控制键位：
- W/S: 前进/后退
- A/D: 左移/右移
- Q/E: 左旋/右旋
- ESC: 退出

支持的指令：
- 轮子控制: {"cmd": "wheel", "vx": 0, "vy": 800, "w": 0}
- 停止: {"cmd": "stop"}
- 关节控制: {"cmd": "joint", "positions": {"1": 2048, "2": 2130}, "time_ms": 500}
"""

import socket
import json
import sys
import time
import keyboard  # pip install keyboard

# ============ 配置 ============
SERVER_PORT = 5000          # 树莓派服务端端口
SPEED = 800                 # 默认速度
ACC = 50                    # 加速度

# ============ 全局变量 ============
sock = None                 # Socket连接
running = True              # 运行标志


def connect_to_server(ip_address):
    """连接到树莓派服务器"""
    global sock
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((ip_address, SERVER_PORT))
        print(f"[INFO] 已连接到树莓派: {ip_address}:{SERVER_PORT}")
        return True
    except Exception as e:
        print(f"[ERROR] 连接失败: {e}")
        return False


def send_command(cmd_dict):
    """发送指令到树莓派"""
    global sock
    try:
        cmd_str = json.dumps(cmd_dict) + '\n'
        sock.sendall(cmd_str.encode('utf-8'))
    except Exception as e:
        print(f"[ERROR] 发送指令失败: {e}")


def send_wheel_command(vx, vy, w):
    """发送轮子控制指令"""
    cmd = {
        "cmd": "wheel",
        "vx": vx,
        "vy": vy,
        "w": w
    }
    send_command(cmd)


def send_stop_command():
    """发送停止指令"""
    cmd = {"cmd": "stop"}
    send_command(cmd)


def keyboard_control_loop():
    """键盘控制主循环"""
    global running

    print("\n========== 控制说明 ==========")
    print("W: 前进  S: 后退")
    print("A: 左移  D: 右移")
    print("Q: 左旋  E: 右旋")
    print("ESC: 退出")
    print("==============================\n")

    last_vx, last_vy, last_w = 0, 0, 0

    try:
        while running:
            vx, vy, w = 0, 0, 0

            # 检测按键状态
            if keyboard.is_pressed('w'):
                vy += SPEED
            if keyboard.is_pressed('s'):
                vy -= SPEED
            if keyboard.is_pressed('d'):
                vx += SPEED
            if keyboard.is_pressed('a'):
                vx -= SPEED
            if keyboard.is_pressed('e'):
                w -= SPEED
            if keyboard.is_pressed('q'):
                w += SPEED

            # ESC退出
            if keyboard.is_pressed('esc'):
                print("[INFO] 退出控制")
                running = False
                break

            # 只在速度变化时发送指令
            if vx != last_vx or vy != last_vy or w != last_w:
                if vx == 0 and vy == 0 and w == 0:
                    send_stop_command()
                else:
                    send_wheel_command(vx, vy, w)
                last_vx, last_vy, last_w = vx, vy, w

            time.sleep(0.05)  # 20Hz更新频率

    except Exception as e:
        print(f"[ERROR] 控制循环异常: {e}")
    finally:
        # 确保停止
        send_stop_command()


def main():
    """主函数"""
    global running

    # 检查命令行参数
    if len(sys.argv) < 2:
        print("用法: python pc_client.py <树莓派IP地址>")
        print("示例: python pc_client.py 192.168.1.100")
        sys.exit(1)

    raspberry_pi_ip = sys.argv[1]

    # 连接到服务器
    if not connect_to_server(raspberry_pi_ip):
        sys.exit(1)

    try:
        # 启动键盘控制
        keyboard_control_loop()
    except KeyboardInterrupt:
        print("\n[INFO] 程序被中断")
    finally:
        # 清理
        send_stop_command()
        if sock:
            sock.close()
        print("[INFO] 已断开连接")


if __name__ == "__main__":
    main()
