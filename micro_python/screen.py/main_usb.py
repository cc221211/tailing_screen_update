######功能实现版 不应该做修改


# 导入必要的库
import json          # 用于JSON数据的解析和生成
import time          # 用于时间相关操作（延时等）
import machine       # 用于硬件相关操作（如重启设备）
from machine import Pin, UART  # 用于硬件引脚控制和UART串口通信
import _thread       # 用于多线程操作
import sys
# 尝试导入struct模块，若导入失败则使用ustruct（适用于嵌入式环境）
import struct
import gc  # 导入垃圾回收模块（用于内存管理）
# 屏幕消息队列
screen_event_queue = []
recive_time = 0  # 接收时间初始化

# 屏幕控制类：负责与屏幕设备通过UART串口通信，处理屏幕事件和数据交互
class  Screen:
    def __init__(self, uart_port=0, baud_rate=9600):
        """
        初始化屏幕控制对象
        :param uart_port: UART串口编号（硬件接口）
        :param baud_rate: 串口通信波特率（与屏幕设备保持一致）
        """
        # 初始化UART串口
       
        self.uart = machine.UART(uart_port, baud_rate, tx=machine.Pin(4), rx=machine.Pin(3))
        # 用于缓存接收到的串口数据
        self.buffer = bytearray()

    def build_frame(self, command: bytes, parameters: bytes) -> bytes:
        """
        构建与屏幕通信的数据包（帧）
        :param command: 命令字节（如页面切换、数据写入等指令）
        :param parameters: 命令参数（如目标页面地址、文本内容等）
        :return: 完整的数据包（带帧头和帧尾）
        """
        #print(f"Building frame with command: {command}, parameters: {parameters}")  # 打印日志
        # 帧格式：帧头(0xEE) + 命令 + 参数 + 帧尾(0xFF\xFC\xFF\xFF)
        return b'\xEE' + command + parameters + b'\xFF\xFC\xFF\xFF'

    def parse_frame(self, data: bytes) -> dict:
        """
        解析从屏幕接收到的数据包（帧）
        :param data: 原始字节数据
        :return: 解析后的字典（包含帧类型、控件ID、数据等信息）
        :raises ValueError: 帧格式无效或无法识别时抛出异常
        """
        # 验证帧头和帧尾是否符合格式
        if len(data) < 8 or data[0:1] != b'\xEE' or data[-4:] != b'\xFF\xFC\xFF\xFF':
            raise ValueError("Invalid frame format")  # 帧格式无效

        # 根据帧长度和特定字段判断帧类型，调用对应解析方法
        if len(data) == 14:
            return self.parse_button_event(data)  # 解析按键事件帧
        # elif data[7:8] == b'\x11':
        #     return self.parse_read_text_frame(data)  # 解析文本控件帧
        else:
            raise ValueError("Unknown frame type")  # 无法识别的帧类型

    def parse_button_event(self, data: bytes) -> dict:
        """
        解析按键事件帧（用户操作屏幕按钮时产生）
        :param data: 按键事件的原始字节数据
        :return: 解析后的字典（包含屏幕ID、控件ID、状态等信息）
        :raises ValueError: 解析失败时抛出异常
        """
        # 按键事件帧固定长度为14字节，不符合则抛出异常
        if len(data) != 14:
            raise ValueError("Button frame must be 14 bytes")

        try:
            # 使用struct模块解析字节数据（按大端模式 unpack）
            _, field1, field2, screen_id, control_id, control_type, subtype, status = \
                struct.unpack('>BBBHHBBB', data[:10])
            # 返回解析后的按键事件信息
            return {
                'frame_type': 'button_event',  # 帧类型：按键事件
                'screen_id': screen_id,        # 屏幕ID
                'control_id': control_id,      # 控件ID（按钮ID）
                'status': status               # 按钮状态（按下/松开等）
            }
        except struct.error as e:
            raise ValueError(f"Button parse error: {e}")  # 解析错误

    # def parse_read_text_frame(self, data: bytes) -> dict:
    #     """
    #     解析文本控件帧（屏幕文本输入框的数据）
    #     :param data: 文本控件的原始字节数据
    #     :return: 解析后的字典（包含屏幕ID、控件ID、文本内容等信息）
    #     :raises ValueError: 解析失败时抛出异常
    #     """
    #     try:
    #         # 解析帧的前8字节，获取基本信息
    #         _, command, sub_cmd, screen_id, control_id, ctrl_type = \
    #             struct.unpack('>BBBHHB', data[:8])
    #         # 提取文本内容（去除末尾的空字符）
    #         text = data[8:-5].decode('utf-8').rstrip('\x00')
    #         # 返回解析后的文本控件信息
    #         return {
    #             'frame_type': 'text_frame',    # 帧类型：文本帧
    #             'screen_id': screen_id,        # 屏幕ID
    #             'control_id': control_id,      # 控件ID（文本框ID）
    #             'text': text                   # 文本内容
    #         }
    #     except (ValueError, UnicodeDecodeError) as e:
    #         raise ValueError(f"Text frame parse error: {e}")  # 解析错误

    def extract_frames(self):
        """
        从缓存的字节数据中提取完整的帧（按帧尾分割）
        :return: 提取到的完整帧列表
        """
        frames = []
        while True:
            # 查找帧尾（0xFF\xFC\xFF\xFF）在缓存中的位置
            frame_end = self.buffer.find(b'\xFF\xFC\xFF\xFF')
            if frame_end == -1:
                break  # 未找到完整帧，退出循环
            # 计算完整帧的结束位置（帧尾长度为4字节）
            frame_end += 4
            # 截取完整帧并添加到列表
            frame = self.buffer[:frame_end]
            frames.append(frame)
            #print(f"Extracted frame: {frame.hex()}")  # 打印提取的帧（十六进制）
            # 更新缓存，移除已提取的帧
            self.buffer = self.buffer[frame_end:]
        return frames

    # def change_page(self, target: bytes):
    #     """
    #     发送页面切换指令到屏幕
    #     :param target: 目标页面的地址（字节数据）
    #     """
    #     # 构建页面切换帧（命令为0xB1），并通过UART发送
    #     frame = self.build_frame(b'\xB1', target)
    #     #print(f"Sending page change frame: {frame.hex()}")  # 打印发送的帧（十六进制）
    #     self.uart.write(frame)
    #     gc.collect()


    def write_frame_to_screen(self,command,page_address, control_address, text):
        """
        向屏幕指定控件写入文本内容
        :param page_address: 页面地址（字节数据）
        :param control_address: 控件地址（字节数据）
            :param text: 要写入的文本内容
            """
        # 编码为UTF-8字节
        text_bytes = text.encode('utf-8')
        #print(f"Text ID: {text}, Text Bytes: {text_bytes}")  # 打印日志
        # 构建参数：页面地址 + 控件地址 + 文本字节
        parameters = page_address + control_address + text_bytes
        # 构建完整帧并发送
        frame = self.build_frame(command, parameters)
        self.uart.write(frame)
        #print(f"Sent frame: {frame.hex()}")  # 打印日志
        gc.collect()


    def process_frame(self, frame):
        """
        处理从屏幕接收到的完整帧（分发到对应逻辑）
        :param frame: 完整的帧数据（字节）
        """
        # 引用全局变量（保存的账号和密码）
        global saved_account, saved_password,selected_goods_id
        try:
            # 解析帧数据
            parsed = self.parse_frame(frame)
            #print(f"Parsed: {parsed}")  # 打印解析结果

            # # 处理文本控件帧（如账号密码输入框内容）
            # if parsed['frame_type'] == 'text_frame':
            #     control_id = parsed['control_id']  # 控件ID
            #     text = parsed['text']              # 文本内容

            #     # 根据控件ID判断是否为账号或密码输入框，更新全局变量
            #     if control_id == 0x0003:
            #         saved_account = text
            #         #print(f"Saved account: {saved_account}")  # 打印更新后的账号
            #     elif control_id == 0x0004:
            #         saved_password = text
            #         #print(f"Saved password: {saved_password}")  # 打印更新后的密码
            #     elif control_id == 0x0006:
            #         saved_pull_url = text
            #         #print(f"Saved pull URL: {saved_pull_url}")  # 打印更新后的拉取URL
            #     elif control_id == 0x0007:
            #         saved_push_url = text
            #         #print(f"Saved push URL: {saved_push_url}")  # 打印更新后的推送URL

            # 处理按键事件帧（用户点击屏幕按钮）
            if parsed['frame_type'] == 'button_event':
                msg = json.dumps({
                "control_type": 16,
                "notify_type": 1,
                "screen_id": parsed['screen_id'],
                "control_id": parsed['control_id'],
                "data": {
                    "state": parsed['status']
                }
            })#.encode('utf-8')

            # 存入队列
            screen_event_queue.append(msg)
            #print("按键事件已加入队列")
        except ValueError as e:
            #print(f"Frame parse error: {e}")  # 打印解析错误
            gc.collect()
        gc.collect()
        
    def serial_listener(self):
        """
        串口监听线程：持续接收屏幕发送的数据，提取完整帧并处理
        """
        while True:
            # 检查UART是否有数据可读
            buffer = bytearray(256)  # 固定大小缓冲区
            while True:
                n = self.uart.readinto(buffer)
                if n:
                    self.buffer.extend(buffer[:n])#
                    frames = self.extract_frames()
                    for frame in frames:
                        self.process_frame(frame)
                #time.sleep(0.05)

    def start(self):
        """
        初始化屏幕并启动串口监听线程
        """
        # 启动串口监听线程（独立线程运行，避免阻塞主逻辑）
        _thread.start_new_thread(self.serial_listener, ())
        #print("Screen service started")  # 打印服务启动信息



# 控件信息表（根据你的表格）
CONTROL_TABLE = {
    (21, 10): "状态信息",
    (21, 20): "IP地址",
    (21, 2): "重置按钮",
    (23, 1): "关机按钮",
    (21, 7): "启动按钮"
}

# 接收缓冲区
rx_buffer = bytearray()  # 全局缓冲区初始化
json_ready_event = _thread.allocate_lock()
json_ready_event.acquire()  # 初始获取锁，使其处于"锁定"状态
json_data = None  # 用于存储解析后的JSON数据
start_flag=False #是否开机
#计算单片机运行时间
def get_uint32_run_time_ms():
    t = time.ticks_ms()
   # #print(f"运行时间: {t} ms")  # 打印运行时间
    if t < 0:
        t += (1 << 32)
    return t


# 处理接收到的命令
def handle_command(cmd, screen):
    global start_flag
    try:
        #cmd = json.loads(cmd_json)
        control_type = cmd.get("control_type")
        cmd_type = cmd.get("cmd_type")

        # 轮询命令
        if control_type == 201 and cmd_type == 1:
            if start_flag==False:
                start_flag=True
                screen.uart.write(b'\xEE\xB1\x00\x00\x15\xFF\xFC\xFF\xFF')#切换主界面
            #print("Received poll command")
            screen.write_frame_to_screen(b'\xB1\x10', b'\x00\x15', b'\x00\x05', f"{0}s")
            if len(screen_event_queue) > 0:
                # 取出并删除队列中的第一条消息
                msg = screen_event_queue.pop(0)
                
                # 发送这条消息
                #print(msg + b'\n')
                print(msg + '\n')
                #print("发送屏幕事件消息:", msg)
                return 201

            else:
                run_time=get_uint32_run_time_ms();
                # 没有消息就发送心跳
                heartbeat = json.dumps({
                "control_type": 201,
                "notify_type": 1,
                "data": {
                    "run_time": run_time
                }
            })#.encode('utf-8')
                #print(heartbeat + b'\n')
                print(heartbeat + '\n')
                #print("发送心跳:", heartbeat)
                return 201

        # 设置文本控件
        elif control_type == 17 and cmd_type == 1:
            screen_id = cmd.get("screen_id")
            control_id = cmd.get("control_id")
            string = cmd.get("data", {}).get("string")
            #print(f"Received set text command: screen_id={screen_id}, control_id={control_id}, string='{string}'")
            if control_id == 20:
                if not string:
                    #print("Network disconnected")
                    # 网络未连接
                    screen.uart.write(b'\xEE\xB1\x23\x00\x15\x00\x08\x01\xFF\xFC\xFF\xFF')#离线图标显示
                else:
                    #print(1234)
                    screen.uart.write(b'\xEE\xB1\x23\x00\x15\x00\x08\x00\xFF\xFC\xFF\xFF')#网络图标显示

            #print(f"Set text: {CONTROL_TABLE.get((screen_id, control_id), 'Unknown')} to '{string}'")
            screen.write_frame_to_screen(b'\xB1\x10', struct.pack('>H', screen_id), struct.pack('>H', control_id), string)
            # 这里可以添加你设置文本控件的逻辑
            return 17

        # 开机指令
        elif control_type == 202 and cmd_type == 1:
            #print("Received power-on command")
            if start_flag==False:
                start_flag=True
                screen.uart.write(b'\xEE\xB1\x00\x00\x15\xFF\xFC\xFF\xFF')#切换主界面
            return 202

        # 关机指令
        elif control_type == 153 and cmd_type == 1:
            #print("Received power-off command")
            #切换到黑屏界面
            screen.uart.write(b'\xEE\xB1\x00\x00\x18\xFF\xFC\xFF\xFF')#切换黑屏界面
            # 单片机休眠逻辑
            msg = {
                "control_type": 153,
                "cmd_type": 1,
                "data": {
                }
            }
            #print(json.dumps(msg).encode('utf-8') + b'\n')
            print(json.dumps(msg) + '\n')
            machine.deepsleep()
        else:
            #print("Unknown command:", cmd)
            return 400

    except Exception as e:
        #print("Failed to parse command:", e)
        return 400


# 串口读取线程函数
def uart_read_thread():
    global rx_buffer, json_ready_event, json_data
    
    brace_count = 0  # 大括号计数器
    json_start = -1  # JSON开始位置（索引）
    
    while True:
        try:
            # 读取一个字节（阻塞读取）
            data = sys.stdin.buffer.read(1)
            if data:
                # 将字节添加到缓冲区
                rx_buffer += data
                
                # 处理新接收的字节
                byte = data[0]  # 获取字节值
                
                # 遇到左大括号
                if byte == 0x7B:  # '{'
                    if brace_count == 0:
                        json_start = len(rx_buffer) - 1  # 记录JSON开始位置
                    brace_count += 1
                
                # 遇到右大括号
                elif byte == 0x7D:  # '}'
                    if brace_count > 0:  # 确保有对应的左括号
                        brace_count -= 1
                        
                        # 当大括号计数归零时，表示找到一个完整的JSON
                        if brace_count == 0 and json_start != -1:
                            # 提取完整的JSON
                            candidate = rx_buffer[json_start:]
                            
                            try:
                                #print("当前缓冲区长度:", len(rx_buffer))
                                # 转换为字符串后解析 JSON
                                json_str = candidate.decode('utf-8')
                                #print("接收到完整的 JSON 数据:", json_str)
                                json_data = json.loads(json_str)
                                #print(f"Complete JSON detected: {json_data}")
                                
                                # # 通知主线程有JSON数据待处理
                                json_ready_event.release()
                                
                                # 清空缓冲区
                                rx_buffer = bytearray()
                                json_start = -1  # 重置开始位置
                                
                            except Exception as e:
                                #print("JSON decode error:", e)
                                # 解析失败，可能需要部分清空缓冲区
                                if json_start > 0:
                                    rx_buffer = rx_buffer[json_start:]
                                    json_start = 0
                                else:
                                    # 如果从开始就解析失败，清空缓冲区
                                    rx_buffer = bytearray()
                                    json_start = -1
                                    brace_count = 0
                
                # 缓冲区溢出处理（保留最后 1024 字节）
                if len(rx_buffer) > 1024:
                    print("Buffer overflow, keeping last 1024 bytes...")
                    # # 如果正在解析JSON，尝试保留可能的部分
                    if json_start >= 0 and json_start < 1024:
                        rx_buffer = rx_buffer[json_start:]
                        json_start = 0
                        # 重新计算大括号计数
                        brace_count = 0
                        for b in rx_buffer:
                            if b == 0x7B:
                                brace_count += 1
                            elif b == 0x7D:
                                brace_count -= 1
                    else:
                        rx_buffer = rx_buffer[-1024:]
                        json_start = -1
                        brace_count = 0
                    
        except Exception as e:
            print("Read error:", e)
        
        # # 短暂休眠避免占用过多CPU
        # time.sleep_ms(10)



def main():
    global json_data, json_ready_event, recive_time
    
    #开启屏幕线程
    screen = Screen(uart_port=1, baud_rate=115200)
    screen.start()
    # 初始化上次更新时间
    last_update_time = get_uint32_run_time_ms()

    # 启动串口读取线程
    _thread.start_new_thread(uart_read_thread, ())
    # 主循环
    while True:
        current_time = get_uint32_run_time_ms()
        elapsed_ms = current_time - recive_time
        elapsed_update_ms = current_time - last_update_time

        # 每 1 秒更新一次显示
        if elapsed_update_ms >= 1000:
            seconds = elapsed_ms // 1000
            minutes = seconds // 60

            if minutes >= 1:
                screen.write_frame_to_screen(b'\xB1\x10', b'\x00\x15', b'\x00\x05', f"{minutes}min")
                ##print(f"{minutes}min")
            elif seconds >= 1:
                screen.write_frame_to_screen(b'\xB1\x10', b'\x00\x15', b'\x00\x05', f"{seconds}s")
                ##print(f"{seconds}s")

            # 更新“上次更新时间”
            last_update_time = current_time

        # 检查是否有JSON数据待处理
        if not json_ready_event.locked():  # 检查锁是否被释放
            #print("有JSON数据待处理")
            # 获取JSON数据并处理
            json_ready_event.acquire()  # 获取锁，表示正在处理
            
            if json_data:
                echo_flag = handle_command(json_data, screen)  # 传入你的screen对象
                recive_time = current_time

                if echo_flag == 202 or echo_flag == 17:
                    #print(json.dumps(json_data).encode('utf-8') + b'\n')
                    print(json.dumps(json_data) + '\n')
                json_data = None  # 处理完成后清空
        

# 程序入口
if __name__ == '__main__':
    gc.collect()  # 强制回收内存
    
    # 模式选择引脚（例如 GPIO2）
    mode_pin = Pin(2, Pin.IN, Pin.PULL_UP)
    led_pin = Pin(8, Pin.OUT)
    if mode_pin.value() == 1:
        led_pin.off()
        print("进入运行模式1：开始接收数据...")
        main()
    else:
        led_pin.on()
        print("进入开发模式：等待 REPL...")