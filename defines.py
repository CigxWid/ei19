import json
def load_calibration(json_path):
    """
    从 JSON 文件读取 calibration 数据

    返回：
        dict: 原始 calibration 结构
    """

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # ---- 基本结构校验 ----
    required_keys = {"id", "homing_offset", "range_min", "range_max"}

    for name, cfg in data.items():
        missing = required_keys - cfg.keys()
        if missing:
            raise ValueError(f"{name} 缺少字段: {missing}")

    return data


# ─── 配置区（根据实际情况修改）────────────────────────────
PORT     = "COM4"
BAUDRATE = 1_000_000

# ──────────────────────────────────────────────────────────

#波特率定义
STS_1M = 0
STS_0_5M = 1
STS_250K = 2
STS_128K = 3
STS_115200 = 4
STS_76800 = 5
STS_57600 = 6
STS_38400 = 7

#内存表定义
#-------EPROM(只读)--------
STS_MODEL_L = 3
STS_MODEL_H = 4

#-------EPROM(读写)--------
STS_ID = 5
STS_BAUD_RATE = 6
STS_MIN_ANGLE_LIMIT_L = 9
STS_MIN_ANGLE_LIMIT_H = 10
STS_MAX_ANGLE_LIMIT_L = 11
STS_MAX_ANGLE_LIMIT_H = 12
STS_CW_DEAD = 26
STS_CCW_DEAD = 27
STS_OFS_L = 31
STS_OFS_H = 32
STS_MODE = 33

#-------SRAM(读写)--------
STS_TORQUE_ENABLE = 40
STS_ACC = 41
STS_GOAL_POSITION_L = 42
STS_GOAL_POSITION_H = 43
STS_GOAL_TIME_L = 44
STS_GOAL_TIME_H = 45
STS_GOAL_SPEED_L = 46
STS_GOAL_SPEED_H = 47
STS_LOCK = 55

#-------SRAM(只读)--------
STS_PRESENT_POSITION_L = 56
STS_PRESENT_POSITION_H = 57
STS_PRESENT_SPEED_L = 58
STS_PRESENT_SPEED_H = 59
STS_PRESENT_LOAD_L = 60
STS_PRESENT_LOAD_H = 61
STS_PRESENT_VOLTAGE = 62
STS_PRESENT_TEMPERATURE = 63
STS_MOVING = 66
STS_PRESENT_CURRENT_L = 69
STS_PRESENT_CURRENT_H = 70

# 指令表
INST_WRITE = 3
INST_READ = 2
INST_PING = 1

INST_SYNC_WRITE = 0x83

# 广播ID
BROADCAST_ID = 0xFE

# 基本发包
def checksum(packet_bytes):
    return ~sum(packet_bytes) & 0xFF

def send_packet(ser, servo_id, instruction, params):
    """
    组装并发送一个完整的指令包，然后等待舵机回包。
    返回舵机回包的原始字节（调试用）。
    """
    length  = 2 + len(params)          # Length = 指令字节(1) + 参数字节数 + 校验和字节(1)
    payload = [servo_id, length, instruction] + params
    packet  = [0xFF, 0xFF] + payload + [checksum(payload)]

    ser.write(bytes(packet))
    response = ser.read(64)            # 最多读 64 字节回包
    print(response)
    return response

# 一级抽象：快捷指令
# PING
def send_ping(ser, servo_id):
    return send_packet(ser, servo_id, INST_PING, [])
# 写一个
def send_write(ser, servo_id, address, data_bytes):
    return send_packet(ser, servo_id, INST_WRITE, [address]+data_bytes)
# 读一个
def send_read(ser, servo_id, address, data_len):
    return send_packet(ser, servo_id, INST_READ, [address, data_len])
# 同步写多个
def send_sync_write(ser, start_addr, data_dict):
    """
    同步写多个舵机

    参数：
        ser         : 串口对象
        start_addr  : 写入起始地址（例如 40 或 0x2A）
        data_dict   : dict
            {
                id1: [data...],
                id2: [data...],
                ...
            }

    要求：
        所有 data 长度必须一致
    """
    # ---- 1. 检查数据长度一致 ----
    lengths = [len(v) for v in data_dict.values()]
    if len(set(lengths)) != 1:
        raise ValueError("所有舵机的数据长度必须一致")

    L = lengths[0]  # 每个舵机的数据长度

    # ---- 2. 构造 params ----
    params = [start_addr, L]

    for sid, data in data_dict.items():
        params.append(sid)
        params.extend(data)

    # ---- 3. 发送 ----
    return send_packet(ser, BROADCAST_ID, INST_SYNC_WRITE, params)

# 二级抽象：写什么？
def set_wheel_mode_single(ser, servo_id):
    """切换到轮子模式：往地址 33 写 1"""
    send_write(ser, servo_id, STS_MODE, [1])

def set_joint_mode_single(ser, servo_id):
    """切换回关节模式：往地址 33 写 0"""
    send_write(ser, servo_id, STS_MODE, [0])

def set_wheel_mode_multi(ser, servo_ids):
    """
    同步设置多个舵机为轮子模式（SYNC WRITE）

    参数：
        ser        : 串口对象
        servo_ids  : 舵机ID列表，例如 [7, 8, 9]
    """
    data = {}
    for sid in servo_ids:
        data[sid] = [1]  # 往地址33写1表示轮子模式
    send_sync_write(ser, STS_MODE, data)

def set_joint_mode_multi(ser, servo_ids):
    """
    同步设置多个舵机为关节模式（SYNC WRITE）

    参数：
        ser        : 串口对象
        servo_ids  : 舵机ID列表，例如 [7, 8, 9]
    """
    data = {}
    for sid in servo_ids:
        data[sid] = [0]  # 往地址33写0表示关节模式
    send_sync_write(ser, STS_MODE, data)

def enable_torque(ser, servo_id):
    """打开扭矩开关"""
    send_write(ser, servo_id, STS_TORQUE_ENABLE, [1])

# 旋转轮子
def encode_speed(speed):
    if speed < 0:
        raw = (-speed) | 0x8000
    else:
        raw = speed
    return raw & 0xFF, (raw >> 8) & 0xFF

def spin_single(ser, servo_id, speed, acc=50):
    """
    设定单个轮子转速。

    speed : 正数 = 正转，负数 = 反转，0 = 停止。范围 -3400 ~ +3400。
    acc   : 加速度，1~254，越小启动越平缓。

    速度编码：负数时把绝对值的最高位（bit 15）置 1。
    """
    spd_lo, spd_hi = encode_speed(speed)
    # 从地址 41 写 7 字节：1, acc, pos=0, pos=0, time=0, time=0, spd_lo, spd_hi
    send_write(ser, servo_id, 41, [acc, 0, 0, 0, 0, spd_lo, spd_hi])

def spin_multi(ser, speed_dict, acc=50):
    """
    同时控制多个轮子（SYNC WRITE）

    speed_dict:
        {
            id1: speed1,
            id2: speed2,
            ...
        }
    acc:
        所有轮子统一加速度
    """

    data = {}

    for sid, speed in speed_dict.items():
        spd_lo, spd_hi = encode_speed(speed)

        # 对齐原来的格式（从地址41开始写7字节）
        data[sid] = [
            acc,
            0, 0,   # pos
            0, 0,   # time
            spd_lo,
            spd_hi
        ]
    # 从地址 41 开始写
    send_sync_write(ser, 41, data)

# 关节模式
def move_single(ser, servo_id, position, time_ms=500, acc=50):
    """
    控制单个舵机转到指定位置（关节模式）

    position : 0 ~ 4095
    time_ms  : 运动时间（ms）
    acc      : 加速度（1~254）
    """

    pos_lo = position & 0xFF
    pos_hi = (position >> 8) & 0xFF

    time_lo = time_ms & 0xFF
    time_hi = (time_ms >> 8) & 0xFF

    # 从地址41写7字节（和轮子模式完全一样！）
    send_write(ser, servo_id, 41, [
        acc,
        pos_lo, pos_hi,
        time_lo, time_hi,
        0, 0   # speed字段在关节模式下可以忽略
    ])

def move_multi(ser, pos_dict, time_ms=500, acc=50):
    """
    同步控制多个关节（SYNC WRITE）

    pos_dict:
        {
            id1: position1,
            id2: position2,
            ...
        }
    """

    data = {}

    for sid, position in pos_dict.items():
        pos_lo = position & 0xFF
        pos_hi = (position >> 8) & 0xFF

        time_lo = time_ms & 0xFF
        time_hi = (time_ms >> 8) & 0xFF

        data[sid] = [
            acc,
            pos_lo, pos_hi,
            time_lo, time_hi,
            0, 0
        ]

    send_sync_write(ser, 41, data)


# 三级抽象：以上行为的具体参数
# === 轮子 ===
# 前进
def wheel_forward(ser):
    spin_multi(ser, {
        7: 1000,    # 左前
        9: -1000,   # 右前
        8: 1000     # 后轮
    })
# 后退
def wheel_backward(ser):
    spin_multi(ser, {
        7: -1000,
        9: 1000,
        8: -1000
    })

# 左旋
def wheel_left(ser):
    spin_multi(ser, {
        7: -800,
        9: -800,
        8: -800
    })

# 右转
def wheel_right(ser):
    spin_multi(ser, {
        7: 800,
        9: 800,
        8: 800
    })

# 停
def wheel_stop(ser):
    spin_multi(ser, {
        7: 0,
        9: 0,
        8: 0
    })

# === 关节 ===
# 初始姿态
def arm_home(ser):
    move_multi(ser, {
        1: 2048,
        2: 2048,
        3: 2048,
        4: 2048,
        5: 2048,
        6: 2048
    }, time_ms=20000)

# 抬起
def arm_up(ser):
    move_multi(ser, {
        1: 2048,
        2: 2130,
        3: 1000,
        4: 2048,
        5: 2048,
        6: 2048
    }, time_ms=30000)

# 放下
def arm_down(ser):
    move_multi(ser, {
        1: 2200,
        2: 2600,
        3: 1800,
    }, time_ms=800)



def move_to_calib_center(ser, cfg):
    target = (-cfg["homing_offset"]) % 4096
    move_single(ser, cfg["id"], target)



def wheel_data(speed, acc=50):
    lo, hi = encode_speed(speed)
    return [acc, 0, 0, 0, 0, lo, hi]
def compute_wheels(vx, vy, w=0):
    v1 = int(-vx*0.866 - vy*0.500 + w)   # 左前
    v2 = int(-vx*0.866 + vy*0.500 + w)   # 右前
    v3 = int(vx      + w)   # 后轮
    return {
        7: v1,
        9: v2,
        8: v3
    }
def apply_motion(ser, vx, vy, w=0):
    speeds = compute_wheels(vx, vy, w)

    data = {
        sid: wheel_data(int(speed))
        for sid, speed in speeds.items()
    }

    send_sync_write(ser, 41, data)

