import time
from machine import Pin, Timer
import json
import _thread

# ========================
# 配置 Soft UART 参数
# ========================
RX_PIN_NUMBER = 3      # 接收引脚（连接到对方的 TX）
TX_PIN_NUMBER = 4      # 发送引脚（连接到对方的 RX）
BAUD_RATE = 9600       # 波特率，建议使用 9600
BIT_TIME_US = 1000000 // BAUD_RATE  # 每位持续时间（微秒）

# 初始化引脚
rx_pin = Pin(RX_PIN_NUMBER, Pin.IN)
tx_pin = Pin(TX_PIN_NUMBER, Pin.OUT)
tx_pin.value(1)  # 确保初始为高电平（空闲状态）

# 接收相关变量
received_bytes = bytearray()
receive_in_progress = False
current_byte = 0
bit_count = 0
start_time = 0

# 用于主循环处理的缓冲区
rx_buffer = bytearray()

# 发送锁，防止发送过程中被中断干扰
send_lock = _thread.allocate_lock()

# ========================
# Soft UART 接收函数（使用中断）
# ========================

def rx_isr(pin):
    """RX引脚中断服务程序，检测起始位"""
    global receive_in_progress, start_time, bit_count, current_byte
    
    # 如果已经在接收中，忽略中断（防重入）
    if receive_in_progress:
        return
    
    # 检查是否是起始位（低电平）
    if pin.value() == 0:
        receive_in_progress = True
        bit_count = 0
        current_byte = 0
        
        # 延迟半个位时间后开始采样数据位
        start_time = time.ticks_us()
        Timer(mode=Timer.ONE_SHOT, period=BIT_TIME_US // 2, callback=bit_timer_callback)

def bit_timer_callback(timer):
    """位定时器回调，采样数据位"""
    global receive_in_progress, current_byte, bit_count, received_bytes
    
    if not receive_in_progress:
        return
    
    # 采样数据位
    if bit_count < 8:
        if rx_pin.value():
            current_byte |= (1 << bit_count)
        bit_count += 1
        
        # 设置下一个采样时间
        Timer(mode=Timer.ONE_SHOT, period=BIT_TIME_US, callback=bit_timer_callback)
    else:
        # 采样停止位
        if rx_pin.value():  # 有效的停止位
            received_bytes.append(current_byte)
        
        # 接收完成
        receive_in_progress = False
        current_byte = 0
        bit_count = 0

# 设置RX引脚中断
rx_pin.irq(trigger=Pin.IRQ_FALLING, handler=rx_isr)

# ========================
# Soft UART 发送函数（TX）
# ========================

def soft_uart_write_byte(byte):
    """
    发送一个字节（8N1，无校验，1停止位）
    """
    for i in range(8):
            print("Sending bit:", (byte >> i) & 0x01)  # 发送第i位
    # 使用锁来保护发送过程
    with send_lock:
        # 起始位（低）
        tx_pin.value(0)
        time.sleep_us(BIT_TIME_US)

        # 发送8位数据（LSB先发）
        for i in range(8):
            tx_pin.value((byte >> i) & 0x01)  # 发送第i位
            time.sleep_us(BIT_TIME_US)

        # 停止位（高）
        tx_pin.value(1)
        time.sleep_us(BIT_TIME_US)

def soft_uart_write(data):
    """
    发送一串字节数据
    """
    for byte in data:
        print(byte.hex())
        soft_uart_write_byte(byte)

# ========================
# JSON 处理相关函数
# ========================

def get_received_data():
    """获取已接收的数据并清空缓冲区"""
    global received_bytes
    # 使用锁来安全地访问共享数据
    with send_lock:
        data = bytes(received_bytes)
        received_bytes = bytearray()
    return data

def is_balanced_braces(data):
    count = 0
    for b in data:
        if b == 0x7B:  # '{'
            count += 1
        elif b == 0x7D:  # '}'
            count -= 1
            if count < 0:
                return False
    return count == 0

def find_json_in_buffer(buffer):
    """
    查找可能完整的JSON对象
    """
    start_idx = -1
    brace_count = 0
    
    for i, byte in enumerate(buffer):
        if byte == 0x7B:  # '{'
            if brace_count == 0:
                start_idx = i  # 记录JSON开始位置
            brace_count += 1
        elif byte == 0x7D:  # '}'
            brace_count -= 1
            if brace_count == 0 and start_idx != -1:
                # 找到完整JSON对象
                return start_idx, i
            elif brace_count < 0:
                # 括号不匹配，重置
                brace_count = 0
                start_idx = -1
    
    return -1, -1  # 未找到完整JSON

def process_uart_data():
    global rx_buffer

    # 获取中断接收的数据
    new_data = get_received_data()
    if new_data:
        rx_buffer += new_data
        print(f"Received {len(new_data)} bytes, buffer size: {len(rx_buffer)}")
        print(f"Raw data: {new_data}")

    # 缓冲区为空则跳过
    if not rx_buffer:
        return

    # 缓冲区溢出处理（保留最后1024字节）
    if len(rx_buffer) > 1024:
        print("Buffer overflow, keeping last 1024 bytes...")
        rx_buffer = rx_buffer[-1024:]

    # 查找完整JSON
    start, end = find_json_in_buffer(rx_buffer)
    if start != -1 and end != -1:
        try:
            # 提取候选JSON字节
            candidate = rx_buffer[start:end+1]
            json_str = candidate.decode('utf-8')
            print(f"Extracted JSON: {json_str}")
            
            json_data = json.loads(json_str)
            print("Parsed JSON data:", json_data)
            
            # 示例响应
            response_data = {
                "control_type": 17,
                "cmd_type": 1,
                "screen_id": 21,
                "control_id": 20,
                "data": {
                    "string": "10.191.5.5"
                }
            }
            
            response = json.dumps(response_data).encode('utf-8') + b'\n'
            soft_uart_write(response)
            print("Response sent")
            
            # 保留未处理的数据
            rx_buffer = rx_buffer[end+1:]
            
        except Exception as e:
            print("JSON processing error:", e)
            # 如果解析失败，可能这个不是有效的JSON，跳过这部分数据
            rx_buffer = rx_buffer[end+1:]
    else:
        # 如果没有完整JSON，但缓冲区较大，可以尝试清理无效数据
        if len(rx_buffer) > 200 and rx_buffer.find(b'{') == -1:
            print("Clearing buffer with no JSON data")
            rx_buffer = bytearray()

# ========================
# 测试函数
# ========================

def test_send():
    """测试发送功能"""
    text = json.dumps({
                "control_type": 16,
                "notify_type": 1,
            })
    text_bytes = text.encode('utf-8')
    print("Testing send:", text_bytes)
    soft_uart_write(text_bytes)

if __name__ == '__main__':
    print("Starting Soft UART JSON processor...")
    print(f"Baud rate: {BAUD_RATE}, Bit time: {BIT_TIME_US}μs")
    print(f"RX Pin: {RX_PIN_NUMBER}, TX Pin: {TX_PIN_NUMBER}")
    
    # 发送测试消息
    test_send()
    
    while True:
        process_uart_data()
       # time.sleep(0.1)  # 稍微增加延迟