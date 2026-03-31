import serial   # pip install pyserial
import time

import keyboard # pip install keyboard

from defines import *

# ──── 主程序 ────────────────────────────────────────────
print(f"连接串口 {PORT}，控制舵机 ID={SERVO_ID}")
#print()
SPEED=800
with serial.Serial(PORT, BAUDRATE, timeout=0.5) as ser:
    
    # 确保在关节模式
    #set_joint_mode(ser, 1)

    #enable_torque(ser, 6)

    set_wheel_mode(ser, 7)
    set_wheel_mode(ser, 8)
    set_wheel_mode(ser, 9)
    time.sleep(1)
    print("WASD 控制，ESC退出")

    while True:
        vx, vy = 0, 0

        if keyboard.is_pressed('d'):
            vx += SPEED
        if keyboard.is_pressed('a'):
            vx -= SPEED
        if keyboard.is_pressed('w'):
            vy += SPEED
        if keyboard.is_pressed('s'):
            vy -= SPEED

        if keyboard.is_pressed('esc'):
            break

        apply_motion(ser, vx, vy)

        time.sleep(0.05)
    #cfgs = load_calibration(f"C:\\Users\\LiHua\\.cache\\huggingface\\lerobot\\calibration\\robots\\so_follower\\my_awesome_follower_arm.json")
    #cfg = cfgs["wrist_flex"]
    #move_to_calib_center(ser, cfg)

    #print("回到初始位置")
    #move_single(ser, 6, 2048)
    #arm_home(ser)
    #time.sleep(5)
    #arm_up(ser)
    time.sleep(5)
    

print("完成！")
