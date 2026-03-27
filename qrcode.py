#!/usr/bin/env python3
"""
二维码生成器 - 从URL或IP地址生成二维码
支持命令行模式和交互模式
"""

import sys
import socket
import argparse

def is_valid_ip(ip_str):
    """检查是否为有效的IP地址"""
    try:
        # 处理可能带端口的情况
        if ':' in ip_str and not ip_str.startswith(('http://', 'https://')):
            ip_part = ip_str.split(':')[0]
        else:
            ip_part = ip_str
        socket.inet_aton(ip_part)
        return True
    except (socket.error, ValueError):
        return False

def generate_qr_code(data, filename="qrcode.png", box_size=10):
    """
    生成二维码并保存为图片文件
    
    参数:
        data: 要编码的数据（URL或IP地址）
        filename: 输出文件名
        box_size: 二维码格子大小
    """
    try:
        # 动态导入，确保导入正确的库
        import qrcode
        from PIL import Image
        
        # 创建二维码对象
        qr = qrcode.QRCode(
            version=1,  # 控制二维码的大小（1-40）
            error_correction=qrcode.constants.ERROR_CORRECT_L,  # 纠错等级
            box_size=box_size,  # 每个格子的像素数
            border=4,  # 边框大小
        )
        
        # 添加数据
        qr.add_data(data)
        qr.make(fit=True)
        
        # 创建图像
        img = qr.make_image(fill_color="black", back_color="white")
        
        # 保存图像
        img.save(filename)
        print(f"✓ 二维码已成功生成！")
        print(f"  数据内容: {data}")
        print(f"  保存文件: {filename}")
        
        return img
        
    except ImportError as e:
        print(f"✗ 缺少必要的库: {e}")
        print("请运行以下命令安装:")
        print("  pip install qrcode[pil]")
        return None
    except Exception as e:
        print(f"✗ 生成二维码时出错: {e}")
        return None

def main():
    # 如果没有命令行参数，进入交互模式
    if len(sys.argv) == 1:
        print("=" * 50)
        print("        二维码生成器 - 交互模式")
        print("=" * 50)
        print("输入URL或IP地址生成二维码")
        print("示例: https://www.example.com")
        print("      http://192.168.1.100:8080")
        print("      192.168.1.100 (会自动添加http://)")
        print("输入 'quit' 退出程序")
        print("-" * 50)
        
        while True:
            user_input = input("\n请输入URL/IP: ").strip()
            
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("再见！")
                break
            
            if not user_input:
                continue
            
            # 处理IP地址
            if is_valid_ip(user_input) and not user_input.startswith(('http://', 'https://')):
                user_input = f"http://{user_input}"
                print(f"ℹ 自动添加协议: {user_input}")
            
            # 询问输出文件名
            filename = input("输出文件名 (直接回车使用 qrcode.png): ").strip()
            if not filename:
                filename = "qrcode.png"
            if not filename.endswith('.png'):
                filename += '.png'
            
            # 询问格子大小
            size_input = input("格子大小 (1-20, 直接回车使用10): ").strip()
            box_size = 10
            if size_input:
                try:
                    box_size = int(size_input)
                    box_size = max(1, min(20, box_size))
                except:
                    print("输入无效，使用默认值10")
            
            # 生成二维码
            img = generate_qr_code(user_input, filename, box_size)
            
            if img:
                show = input("是否打开图片? (y/n): ").lower().strip()
                if show == 'y':
                    try:
                        img.show()
                        print("已打开图片")
                    except Exception as e:
                        print(f"无法打开图片: {e}")
        
    else:
        # 命令行模式
        parser = argparse.ArgumentParser(
            description='从URL或IP地址生成二维码',
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
示例用法:
  python qr_generator.py https://www.example.com
  python qr_generator.py http://192.168.1.100:8080
  python qr_generator.py 192.168.1.100 -o server_qr.png
  python qr_generator.py https://github.com -s 15
            """
        )
        
        parser.add_argument(
            'input',
            help='要生成二维码的URL或IP地址（可以包含端口号）'
        )
        parser.add_argument(
            '-o', '--output',
            default='qrcode.png',
            help='输出文件名 (默认: qrcode.png)'
        )
        parser.add_argument(
            '-s', '--size',
            type=int,
            default=10,
            help='二维码格子大小 (默认: 10)'
        )
        
        args = parser.parse_args()
        
        # 处理输入数据
        data = args.input.strip()
        
        # 如果是IP地址但没有协议前缀，自动添加http://
        if is_valid_ip(data.split(':')[0]) and not data.startswith(('http://', 'https://')):
            data = f"http://{data}"
            print(f"ℹ 检测到IP地址，自动添加协议: {data}")
        
        # 生成二维码
        img = generate_qr_code(data, args.output, args.size)
        
        if img:
            # 询问是否显示二维码
            try:
                show = input("\n是否立即打开二维码图片? (y/n): ").lower().strip()
                if show == 'y':
                    img.show()
                    print("已打开图片")
            except:
                pass

if __name__ == "__main__":
    # 检查是否安装了必要的库
    try:
        import qrcode
        from PIL import Image
    except ImportError:
        print("✗ 缺少必要的库，请先安装:")
        print("  pip install qrcode[pil]")
        print("\n安装完成后，请重新运行此脚本")
        sys.exit(1)
    
    main()