#!/usr/bin/env python3
"""
PC客户端 - 通过局域网控制树莓派机械臂小车（支持键盘/语音双模式）
================================================================
功能：
1. 连接树莓派TCP服务器
2. 支持键盘控制和语音控制两种模式
3. 按 TAB 键切换模式

使用方法：
1. 先在树莓派上运行: python3 raspberry_pi_server.py
2. 在PC上运行: python pc_client.py <树莓派IP地址>

控制键位（键盘模式）：
- W/S: 前进/后退
- A/D: 左移/右移
- Q/E: 左旋/右旋
- ESC: 退出
- TAB: 切换到语音模式

语音指令（语音模式）：
- "前进": 前进
- "后退": 后退
- "左走"/"左移": 左移
- "右走"/"右移": 右移
- "左旋": 左旋
- "右旋": 右旋
- "停止"/"停": 停止
- 说"键盘"或按 ESC: 切换回键盘模式

依赖安装：
pip install keyboard sherpa_onnx librosa sounddevice numpy
"""

import socket
import json
import sys
import time
import threading
import keyboard  # pip install keyboard

# ============ 语音相关导入 ============
try:
    import sherpa_onnx
    from sherpa_onnx import OfflineRecognizer, VadModelConfig, SileroVadModelConfig, VoiceActivityDetector
    import librosa
    import sounddevice as sd
    import numpy as np
    VOICE_SUPPORT = True
except ImportError:
    VOICE_SUPPORT = False
    print("[WARN] 语音模块未安装，仅支持键盘控制")
    print("[WARN] 安装语音依赖: pip install sherpa_onnx librosa sounddevice numpy")

# ============ 配置 ============
SERVER_PORT = 5000          # 树莓派服务端端口
SPEED = 800                 # 默认速度
ACC = 50                    # 加速度

# 语音模型路径（相对于voice-control文件夹）
ASR_PATH = 'voice-control/model/ASR/sherpa-onnx-paraformer-zh-small-2024-03-09'
VAD_PATH = 'voice-control/model/VAD'
SAMPLE_RATE = 16000

# ============ 全局变量 ============
sock = None                 # Socket连接
running = True              # 运行标志
current_mode = "keyboard"   # 当前模式: "keyboard" 或 "voice"
last_command_time = 0       # 上次发送指令时间

# 语音相关全局变量
asr = None                  # 语音识别器
vad = None                  # 语音活动检测器
voice_thread = None         # 语音线程


# ============ 基础通信函数 ============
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
    global sock, last_command_time
    try:
        cmd_str = json.dumps(cmd_dict) + '\n'
        sock.sendall(cmd_str.encode('utf-8'))
        last_command_time = time.time()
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


# ============ 语音控制模块 ============
class ASR:
    """语音识别基类"""
    def __init__(self):
        self._recognizer = OfflineRecognizer()
        raise NotImplementedError

    def transcribe(self, audio, sample_rate=16000):
        if isinstance(audio, str):
            audio, _ = librosa.load(audio, sr=sample_rate)
        s = self._recognizer.create_stream()
        s.accept_waveform(sample_rate, audio)
        self._recognizer.decode_stream(s)
        return s.result.text


class Paraformer(ASR):
    """Paraformer语音识别模型"""
    def __init__(self, model_path, tokens_path, num_threads=8, provider='cpu'):
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_paraformer(
            paraformer=model_path,
            tokens=tokens_path,
            num_threads=num_threads,
            provider=provider,
        )


def init_voice_recognition():
    """初始化语音识别模块"""
    global asr, vad
    
    if not VOICE_SUPPORT:
        return False
    
    try:
        print("[INFO] 正在加载语音识别模型...")
        asr = Paraformer(
            model_path=f'{ASR_PATH}/model.int8.onnx',
            tokens_path=f'{ASR_PATH}/tokens.txt',
        )
        
        config = VadModelConfig(
            SileroVadModelConfig(
                model=f'{VAD_PATH}/silero_vad.onnx',
                min_silence_duration=0.25,
            ),
            sample_rate=SAMPLE_RATE
        )
        window_size = config.silero_vad.window_size
        vad = VoiceActivityDetector(config, buffer_size_in_seconds=100)
        
        print("[INFO] 语音识别模型加载完成")
        return True
    except Exception as e:
        print(f"[ERROR] 语音模块初始化失败: {e}")
        return False


def parse_voice_command(text):
    """解析语音指令为运动参数
    
    返回: (vx, vy, w, should_stop, switch_to_keyboard)
    """
    text = text.strip().lower()
    
    # 切换回键盘模式
    if '键盘' in text:
        return 0, 0, 0, True, True
    
    # 停止指令
    if '停止' in text or '停' in text:
        return 0, 0, 0, True, False
    
    # 前进
    if '前进' in text or '前' in text:
        return 0, SPEED, 0, False, False
    
    # 后退
    if '后退' in text or '后' in text or '退' in text:
        return 0, -SPEED, 0, False, False
    
    # 左移
    if '左走' in text or '左移' in text:
        return -SPEED, 0, 0, False, False
    
    # 右移
    if '右走' in text or '右移' in text:
        return SPEED, 0, 0, False, False
    
    # 左旋
    if '左旋' in text:
        return 0, 0, SPEED, False, False
    
    # 右旋
    if '右旋' in text:
        return 0, 0, -SPEED, False, False
    
    # 无法识别的指令，保持当前状态
    return None, None, None, False, False


def voice_control_loop():
    """语音控制主循环（在线程中运行）"""
    global running, current_mode
    
    if not VOICE_SUPPORT or asr is None or vad is None:
        print("[ERROR] 语音模块未初始化")
        return
    
    samples_per_read = int(0.1 * SAMPLE_RATE)
    window_size = vad.config.silero_vad.window_size
    buffer = []
    idx = 1
    
    print("\n[VIOCE] 语音控制已启动，请说话...")
    print("[VOICE] 可用指令: 前进、后退、左移、右移、左旋、右旋、停止")
    print("[VOICE] 说'键盘'或按ESC切换回键盘模式\n")
    
    try:
        with sd.InputStream(channels=1, dtype="float32", samplerate=SAMPLE_RATE) as s:
            while running and current_mode == "voice":
                samples, _ = s.read(samples_per_read)
                samples = samples.reshape(-1)
                
                buffer = np.concatenate([buffer, samples])
                while len(buffer) > window_size:
                    vad.accept_waveform(buffer[:window_size])
                    buffer = buffer[window_size:]
                
                while not vad.empty() and current_mode == "voice":
                    text = asr.transcribe(vad.front.samples, sample_rate=SAMPLE_RATE)
                    vad.pop()
                    
                    if len(text.strip()) > 0:
                        print(f"\n[VOICE] 识别到: {text}")
                        
                        vx, vy, w, should_stop, switch_to_keyboard = parse_voice_command(text)
                        
                        if switch_to_keyboard:
                            print("[VOICE] 切换到键盘模式")
                            switch_mode("keyboard")
                            break
                        elif should_stop:
                            send_stop_command()
                            print("[VOICE] 指令: 停止")
                        elif vx is not None:
                            send_wheel_command(vx, vy, w)
                            print(f"[VOICE] 指令: vx={vx}, vy={vy}, w={w}")
                        else:
                            print("[VOICE] 未识别的指令")
                        
                        idx += 1
                
                time.sleep(0.01)
                
    except Exception as e:
        print(f"[ERROR] 语音控制异常: {e}")
    finally:
        print("[VOICE] 语音控制已停止")


# ============ 模式切换 ============
def switch_mode(new_mode):
    """切换控制模式"""
    global current_mode, voice_thread
    
    if new_mode == current_mode:
        return
    
    current_mode = new_mode
    
    if new_mode == "keyboard":
        print("\n[MODE] ========== 键盘控制模式 ==========")
        print("[MODE] W/S: 前进/后退  A/D: 左移/右移")
        print("[MODE] Q/E: 左旋/右旋  ESC: 退出")
        print("[MODE] TAB: 切换到语音模式")
        print("=====================================\n")
    elif new_mode == "voice":
        print("\n[MODE] ========== 语音控制模式 ==========")
        print("[MODE] 请说话: 前进、后退、左移、右移、左旋、右旋、停止")
        print("[MODE] 说'键盘'或按ESC切换回键盘模式")
        print("=====================================\n")
        
        # 启动语音线程
        voice_thread = threading.Thread(target=voice_control_loop, daemon=True)
        voice_thread.start()


# ============ 键盘控制 ============
def keyboard_control_loop():
    """键盘控制主循环"""
    global running, current_mode
    
    print("\n========== 键盘控制模式 ==========")
    print("W: 前进  S: 后退")
    print("A: 左移  D: 右移")
    print("Q: 左旋  E: 右旋")
    print("ESC: 退出")
    print("TAB: 切换到语音模式")
    print("================================\n")
    
    last_vx, last_vy, last_w = 0, 0, 0
    
    try:
        while running and current_mode == "keyboard":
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
            
            # TAB切换模式
            if keyboard.is_pressed('tab'):
                if VOICE_SUPPORT:
                    switch_mode("voice")
                    break
                else:
                    print("[WARN] 语音模块未安装，无法切换")
                    time.sleep(0.5)  # 防止重复触发
            
            # 只在速度变化时发送指令
            if vx != last_vx or vy != last_vy or w != last_w:
                if vx == 0 and vy == 0 and w == 0:
                    send_stop_command()
                else:
                    send_wheel_command(vx, vy, w)
                last_vx, last_vy, last_w = vx, vy, w
            
            time.sleep(0.05)  # 20Hz更新频率
            
    except Exception as e:
        print(f"[ERROR] 键盘控制异常: {e}")
    finally:
        send_stop_command()


# ============ 主函数 ============
def main():
    """主函数"""
    global running, current_mode
    
    # 检查命令行参数
    if len(sys.argv) < 2:
        print("用法: python pc_client.py <树莓派IP地址>")
        print("示例: python pc_client.py 192.168.1.100")
        sys.exit(1)
    
    raspberry_pi_ip = sys.argv[1]
    
    # 连接到服务器
    if not connect_to_server(raspberry_pi_ip):
        sys.exit(1)
    
    # 初始化语音模块（如果可用）
    if VOICE_SUPPORT:
        init_voice_recognition()
    
    try:
        # 主循环：根据当前模式切换
        while running:
            if current_mode == "keyboard":
                keyboard_control_loop()
            elif current_mode == "voice":
                # 语音模式时，主线程等待，监听ESC键退出
                while running and current_mode == "voice":
                    if keyboard.is_pressed('esc'):
                        print("[INFO] 退出语音模式")
                        switch_mode("keyboard")
                        break
                    time.sleep(0.1)
            else:
                break
                
    except KeyboardInterrupt:
        print("\n[INFO] 程序被中断")
    finally:
        running = False
        send_stop_command()
        if sock:
            sock.close()
        print("[INFO] 已断开连接")


if __name__ == "__main__":
    main()
