import asyncio
import serial
import time
import sys
import threading
from bleak import BleakClient

WHILL_MAC = "41B72FBC-D684-DA39-A6D0-5DF1EB1CA23F"
CHAR_UUID = "70542231-5af9-4e16-a725-e350c6a223e3"
TGAM_PORT = "/dev/tty.usbmodem8D73347A48571"
BAUDRATE  = 57600

CMD_STOP    = bytes.fromhex("01000001")
CMD_FORWARD = bytes.fromhex("01014444")

RESET  = "\033[0m"
BOLD   = "\033[1m"
CYAN   = "\033[96m"
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"

is_driving = False
last_blink_time = 0
last_raw_val = 0
BLINK_SLOPE_THRESHOLD = 600

def draw_bar(value, length=20):
    filled = int(round(length * value / 100.0))
    return '█' * filled + '░' * (length - filled)

def bci_worker():
    global last_blink_time, last_raw_val, is_driving
    try:
        ser = serial.Serial(TGAM_PORT, BAUDRATE, timeout=0.5)
        print(f"{GREEN}✅ 脑波模块连接成功！{RESET}")
        while True:
            if ser.in_waiting > 0:
                if ser.read(1) == b'\xaa':
                    if ser.read(1) == b'\xaa':
                        plength_b = ser.read(1)
                        if not plength_b: continue
                        plength = ord(plength_b)
                        if plength > 169: continue
                        payload = ser.read(plength)
                        if len(payload) < plength: continue
                        checksum_b = ser.read(1)
                        if not checksum_b: continue
                        calc_sum = (~(sum(payload) & 0xFF)) & 0xFF
                        if calc_sum == ord(checksum_b):
                            i = 0
                            while i < len(payload):
                                code = payload[i]; i += 1
                                if code == 0x80:
                                    vlength = payload[i]; i += 1
                                    high = payload[i]; low = payload[i+1]
                                    raw_val = (high << 8) | low
                                    if raw_val > 32767: raw_val -= 65536
                                    i += vlength
                                    diff = abs(raw_val - last_raw_val)
                                    last_raw_val = raw_val
                                    if diff > BLINK_SLOPE_THRESHOLD:
                                        now = time.time()
                                        gap = now - last_blink_time
                                        if gap > 0.4:
                                            if not is_driving:
                                                is_driving = True
                                                print(f"\n{GREEN}{BOLD}🟢 眨眼识别 —— 轮椅启动！{RESET}\n")
                                            else:
                                                if gap <= 1.5:
                                                    is_driving = False
                                                    print(f"\n{RED}{BOLD}🛑 双眨眼 —— 刹车！{RESET}\n")
                                                else:
                                                    print(f"\n{YELLOW}⚠️ 1.5秒内再眨一次确认刹车{RESET}\n")
                                            last_blink_time = now
                                elif code == 0x04:
                                    attention = payload[i]; i += 1
                                    bar = draw_bar(attention)
                                    status = f"{GREEN}【前进中】{RESET}" if is_driving else f"{CYAN}【待命】{RESET}"
                                    sys.stdout.write(f"\r脑电 {bar} {attention:03d}% {status}    ")
                                    sys.stdout.flush()
                                elif code == 0x02:
                                    signal = payload[i]; i += 1
                                    if signal > 50:
                                        print(f"\r{YELLOW}⚠️ 电极脱落！请压紧！{RESET}")
                                else:
                                    if code < 0x7F: i += 1
                                    else:
                                        if i < len(payload): i += 1 + payload[i]
                                        else: break
            else:
                time.sleep(0.001)
    except Exception as e:
        print(f"\n{RED}❌ 脑波断开: {e}{RESET}")

async def ble_worker():
    print(f"{CYAN}连接轮椅中...{RESET}")
    async with BleakClient(WHILL_MAC) as client:
        print(f"{GREEN}✅ 轮椅连接成功！{RESET}")
        for _ in range(20):
            await client.write_gatt_char(CHAR_UUID, CMD_STOP, response=False)
            await asyncio.sleep(0.05)
        print(f"{GREEN}初始化完成！戴好头环，眨眼启动！{RESET}\n")
        last_state = None
        while True:
            cmd = CMD_FORWARD if is_driving else CMD_STOP
            if cmd != last_state:
                msg = "🚀 前进！" if is_driving else "🛑 停止"
                print(f"\n[轮椅] {msg}\n")
                last_state = cmd
            try:
                await client.write_gatt_char(CHAR_UUID, cmd, response=False)
            except:
                pass
            await asyncio.sleep(0.05)

async def main():
    print(f"{CYAN}{BOLD}===== 脑控轮椅启动 ====={RESET}")
    threading.Thread(target=bci_worker, daemon=True).start()
    await ble_worker()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{YELLOW}安全退出{RESET}")
