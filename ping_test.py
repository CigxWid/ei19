
import serial  # pip install pyserial

from defines import *
import time

with serial.Serial(PORT, BAUDRATE, timeout=0.5) as ser:

    
    ser.reset_input_buffer()
    ser.reset_output_buffer()

    for id in [7,8,9]:
        print("Trying:", id)
        send_packet(ser, id, INST_PING, [])        
        time.sleep(0.02)
        resp = ser.read(64)
        print(resp)
    exit(0)
    
