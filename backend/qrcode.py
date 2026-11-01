#!/usr/bin/env python3
"""Generate QR codes from URLs or IP addresses in CLI or interactive mode."""

import sys
import socket
import argparse

def is_valid_ip(ip_str):
    """Return whether the value contains a valid IP address."""
    try:
        # Accept an optional port.
        if ':' in ip_str and not ip_str.startswith(('http://', 'https://')):
            ip_part = ip_str.split(':')[0]
        else:
            ip_part = ip_str
        socket.inet_aton(ip_part)
        return True
    except (socket.error, ValueError):
        return False

def generate_qr_code(data, filename="qrcode.png", box_size=10):
    """Generate and save a QR code for a URL or IP address."""
    try:
        # Import lazily to ensure the intended library is available.
        import qrcode
        from PIL import Image
        
        # Create the QR code object.
        qr = qrcode.QRCode(
            version=1,  # QR code size (1-40)
            error_correction=qrcode.constants.ERROR_CORRECT_L,  # Error-correction level
            box_size=box_size,  # Pixels per module
            border=4,  # Border width
        )
        
        # Add the payload.
        qr.add_data(data)
        qr.make(fit=True)
        
        # Render the image.
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Save the image.
        img.save(filename)
        print("✓ QR code generated successfully!")
        print(f"  Data: {data}")
        print(f"  Saved to: {filename}")
        
        return img
        
    except ImportError as e:
        print(f"✗ Missing required library: {e}")
        print("Install it with:")
        print("  pip install qrcode[pil]")
        return None
    except Exception as e:
        print(f"✗ Failed to generate QR code: {e}")
        return None

def main():
    # Enter interactive mode when no command-line arguments are provided.
    if len(sys.argv) == 1:
        print("=" * 50)
        print("        QR Code Generator - Interactive Mode")
        print("=" * 50)
        print("Enter a URL or IP address to generate a QR code")
        print("Example: https://www.example.com")
        print("      http://192.168.1.100:8080")
        print("      192.168.1.100 (http:// is added automatically)")
        print("Enter 'quit' to exit")
        print("-" * 50)
        
        while True:
            user_input = input("\nEnter URL/IP: ").strip()
            
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("Goodbye!")
                break
            
            if not user_input:
                continue
            
            # Normalize IP addresses.
            if is_valid_ip(user_input) and not user_input.startswith(('http://', 'https://')):
                user_input = f"http://{user_input}"
                print(f"ℹ Added protocol: {user_input}")
            
            # Request an output filename.
            filename = input("Output filename (press Enter for qrcode.png): ").strip()
            if not filename:
                filename = "qrcode.png"
            if not filename.endswith('.png'):
                filename += '.png'
            
            # Request the module size.
            size_input = input("Module size (1-20, press Enter for 10): ").strip()
            box_size = 10
            if size_input:
                try:
                    box_size = int(size_input)
                    box_size = max(1, min(20, box_size))
                except:
                    print("Invalid input; using the default value 10")
            
            # Generate the QR code.
            img = generate_qr_code(user_input, filename, box_size)
            
            if img:
                show = input("Open the image? (y/n): ").lower().strip()
                if show == 'y':
                    try:
                        img.show()
                        print("Image opened")
                    except Exception as e:
                        print(f"Could not open image: {e}")
        
    else:
        # Command-line mode
        parser = argparse.ArgumentParser(
            description='Generate a QR code from a URL or IP address',
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
Examples:
  python qr_generator.py https://www.example.com
  python qr_generator.py http://192.168.1.100:8080
  python qr_generator.py 192.168.1.100 -o server_qr.png
  python qr_generator.py https://github.com -s 15
            """
        )
        
        parser.add_argument(
            'input',
            help='URL or IP address to encode; may include a port'
        )
        parser.add_argument(
            '-o', '--output',
            default='qrcode.png',
            help='Output filename (default: qrcode.png)'
        )
        parser.add_argument(
            '-s', '--size',
            type=int,
            default=10,
            help='QR code module size (default: 10)'
        )
        
        args = parser.parse_args()
        
        # Normalize input data.
        data = args.input.strip()
        
        # Add http:// to IP addresses without a scheme.
        if is_valid_ip(data.split(':')[0]) and not data.startswith(('http://', 'https://')):
            data = f"http://{data}"
            print(f"ℹ Detected an IP address and added a protocol: {data}")
        
        # Generate the QR code.
        img = generate_qr_code(data, args.output, args.size)
        
        if img:
            # Ask whether to open the QR code.
            try:
                show = input("\nOpen the QR code now? (y/n): ").lower().strip()
                if show == 'y':
                    img.show()
                    print("Image opened")
            except:
                pass

if __name__ == "__main__":
    # Check required dependencies.
    try:
        import qrcode
        from PIL import Image
    except ImportError:
        print("✗ Missing required libraries. Install them first:")
        print("  pip install qrcode[pil]")
        print("\nRun this script again after installation")
        sys.exit(1)
    
    main()
