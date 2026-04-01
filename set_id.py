#!/usr/bin/env python
"""
Demo 1: 设置舵机编号（ID）
===============================
飞特舵机的 ID 存储在舵机内部的 EPROM 中。
EPROM 默认是加锁的，修改前必须先解锁，改完后再重新上锁。

通信协议格式（每条指令都是这样一个字节串）：
  [0xFF] [0xFF] [ID] [Length] [Instruction] [Param0 ...] [Checksum]
   固定头  固定头  目标  后续字节数   指令类型      参数...        校验和

校验和算法：
  checksum = ~(ID + Length + Instruction + Param0 + ... + ParamN) & 0xFF
"""

import serial  # pip install pyserial

from defines import *
#import time
# ─── 配置区（根据实际情况修改）────────────────────────────
OLD_ID    = 6                          # 舵机当前 ID
NEW_ID    = 1                          # 想要改成的新 ID
# ──────────────────────────────────────────────────────────

print(f"准备将舵机 ID 从 {OLD_ID} 改为 {NEW_ID}")

with serial.Serial(PORT, BAUDRATE, timeout=0.5) as ser:

    ser.reset_input_buffer()
    ser.reset_output_buffer()

    print("Step 0: Ping")
    #send_packet(ser, OLD_ID, INST_PING, [])
    send_ping(ser, OLD_ID)
    #exit(0)
    # 第一步：解锁 EPROM（写 0 到地址 55）
    print("Step 1: 解锁 EPROM ...")
    send_write(ser, OLD_ID, STS_LOCK, [0])

    # 第二步：把新 ID 写入地址 5
    print(f"Step 2: 写入新 ID = {NEW_ID} ...")
    send_write(ser, OLD_ID, STS_ID, [NEW_ID])

    # 第三步：用新 ID 重新上锁 EPROM（写 1 到地址 55）
    print("Step 3: 重新锁定 EPROM ...")
    send_write(ser, NEW_ID, STS_LOCK, [1])

    ser.close()

print(f"完成！舵机 ID 已更改为 {NEW_ID}")
print("提示：断电再上电后，新 ID 即可生效（部分型号立即生效）。")
