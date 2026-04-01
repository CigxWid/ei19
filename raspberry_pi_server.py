#!/usr/bin/env python3
"""
树莓派服务端 - 接收PC指令控制机械臂小车
======================================
功能：
1. 创建TCP服务器，监听PC连接
2. 接收JSON格式指令
3. 调用defines.py控制舵机

启动时自动初始化：
- 轮子舵机(7,8,9)设为轮子模式
- 机械臂舵机(1-6)设为关节模式

指令格式：
- 轮子控制: {"cmd": "wheel", "vx": 0, "vy": 800, "w": 0}
- 停止: {"cmd": "stop"}
- 关节控制: {"cmd": "joint", "positions": {"1": 2048, "2": 2130}, "time_ms": 500}
"""

import socket
import json
import serial
import time
import threading
from defines import *

# ============ 配置 ============
SERVER_PORT = 5000          # TCP监听端口
#SERIAL_PORT = "/dev/ttyUSB0"  # 树莓派上的串口（根据实际情况修改）
SERIAL_PORT = "/dev/ttyACM0"  # 备用串口
BAUDRATE = 1_000_000

# 舵机ID配置
WHEEL_SERVOS = [7, 8, 9]    # 轮子舵机ID
ARM_SERVOS = [1, 2, 3, 4, 5, 6]  # 机械臂舵机ID

# ============ 全局变量 ============
ser = None                  # 串口对象
client_socket = None        # 当前连接的客户端
running = True              # 服务器运行标志


def init_serial():
    """初始化串口连接"""
    global ser
    try:
        ser = serial.Serial(SERIAL_PORT, BAUDRATE, timeout=0.5)
        print(f"[INFO] 串口已打开: {SERIAL_PORT}")
        return True
    except Exception as e:
        print(f"[ERROR] 串口打开失败: {e}")
        return False


def init_servos():
    """初始化舵机模式 - 轮子舵机设为轮子模式，机械臂舵机设为关节模式"""
    try:
        # 轮子舵机设为轮子模式
        set_wheel_mode_multi(ser, WHEEL_SERVOS)
        print(f"[INFO] 轮子舵机 {WHEEL_SERVOS} 已设置为轮子模式")

        # 机械臂舵机设为关节模式
        set_joint_mode_multi(ser, ARM_SERVOS)
        print(f"[INFO] 机械臂舵机 {ARM_SERVOS} 已设置为关节模式")

        return True
    except Exception as e:
        print(f"[ERROR] 舵机初始化失败: {e}")
        return False


def handle_wheel_command(vx, vy, w):
    """处理轮子运动指令"""
    apply_motion(ser, vx, vy, w)
    print(f"[ACTION] 轮子运动: vx={vx}, vy={vy}, w={w}")


def handle_stop_command():
    """处理停止指令"""
    wheel_stop(ser)
    print("[ACTION] 停止运动")


def handle_joint_command(positions, time_ms=500):
    """处理关节运动指令"""
    # 转换positions格式
    pos_dict = {int(k): v for k, v in positions.items()}
    move_multi(ser, pos_dict, time_ms=time_ms)
    print(f"[ACTION] 关节运动: positions={pos_dict}, time_ms={time_ms}")


def process_command(cmd_str):
    """解析并执行指令"""
    try:
        cmd = json.loads(cmd_str)
        cmd_type = cmd.get("cmd")

        if cmd_type == "wheel":
            vx = cmd.get("vx", 0)
            vy = cmd.get("vy", 0)
            w = cmd.get("w", 0)
            handle_wheel_command(vx, vy, w)

        elif cmd_type == "stop":
            handle_stop_command()

        elif cmd_type == "joint":
            positions = cmd.get("positions", {})
            time_ms = cmd.get("time_ms", 500)
            handle_joint_command(positions, time_ms)

        else:
            print(f"[WARN] 未知指令类型: {cmd_type}")

    except json.JSONDecodeError as e:
        print(f"[ERROR] JSON解析失败: {e}")
    except Exception as e:
        print(f"[ERROR] 执行指令失败: {e}")


def handle_client(conn, addr):
    """处理客户端连接"""
    global client_socket
    client_socket = conn
    print(f"[INFO] 客户端已连接: {addr}")

    buffer = ""
    try:
        while running:
            data = conn.recv(1024)
            if not data:
                break

            buffer += data.decode('utf-8')

            # 处理多条指令（以换行分隔）
            while '\n' in buffer:
                line, buffer = buffer.split('\n', 1)
                line = line.strip()
                if line:
                    process_command(line)

    except ConnectionResetError:
        print("[INFO] 客户端断开连接")
    except Exception as e:
        print(f"[ERROR] 客户端处理异常: {e}")
    finally:
        client_socket = None
        conn.close()
        print(f"[INFO] 客户端连接已关闭: {addr}")


def start_server():
    """启动TCP服务器"""
    global running

    # 初始化串口
    if not init_serial():
        print("[ERROR] 串口初始化失败，服务器无法启动")
        return

    # 初始化舵机模式
    if not init_servos():
        print("[ERROR] 舵机初始化失败，服务器无法启动")
        return

    # 创建TCP服务器
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('0.0.0.0', SERVER_PORT))
    server.listen(1)

    print(f"[INFO] 服务器已启动，监听端口: {SERVER_PORT}")
    print(f"[INFO] 等待PC客户端连接...")

    try:
        while running:
            server.settimeout(1.0)  # 设置超时以便检查running标志
            try:
                conn, addr = server.accept()
                handle_client(conn, addr)
            except socket.timeout:
                continue
    except KeyboardInterrupt:
        print("\n[INFO] 收到中断信号，正在关闭服务器...")
    finally:
        running = False
        server.close()
        if ser:
            ser.close()
        print("[INFO] 服务器已关闭")


if __name__ == "__main__":
    start_server()
