#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键公网发布脚本
================
让任何人在任何地方访问你的网站。
推荐使用 Cpolar（国内服务，免费，速度快）

使用方法:
  python deploy.py

然后按提示选择方案即可。
"""

import os
import sys
import threading
import time
import subprocess
import webbrowser

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())

# ==================== 启动Flask ====================

def start_flask():
    from app import app, init_database
    try: init_database()
    except: pass
    app.run(debug=False, host='0.0.0.0', port=5000)

flask_thread = threading.Thread(target=start_flask, daemon=True)
flask_thread.start()
time.sleep(2)

print("=" * 55)
print("  高中物理好题分享网站 — 公网发布")
print("=" * 55)
print()
print("  ✅ 本地服务器已启动")
print(f"  📍 http://127.0.0.1:5000")
print(f"  📍 http://192.168.2.28:5000 (同WiFi可访问)")
print()
print("  现在让外网也能访问...")
print()

# ==================== 方案菜单 ====================

while True:
    print("┌─────────────────────────────────────────────┐")
    print("│  请选择发布方式：                            │")
    print("│                                             │")
    print("│  [1] Cpolar 内网穿透（推荐，国内免费）       │")
    print("│  [2] 部署到 Render（国外免费云托管）        │")
    print("│  [3] 部署到 PythonAnywhere（国外免费）      │")
    print("│  [4] 仅局域网可用 (同WiFi同学可访问)        │")
    print("│  [0] 退出                                   │")
    print("└─────────────────────────────────────────────┘")
    print()

    choice = input("  请输入数字 [0-4]: ").strip()

    if choice == '1':
        print()
        print("=" * 55)
        print("  方案一: Cpolar 内网穿透（推荐）")
        print("=" * 55)
        print()
        print("  Cpolar 是国内的内网穿透工具，免费版够用")
        print()
        print("  📋 安装步骤：")
        print("  ─────────────────────────────────────────")
        print("  第1步：打开 https://www.cpolar.com")
        print("  → 下载 Windows 版本客户端")
        print("  → 下载后解压得到 cpolar.exe")
        print()
        print("  第2步：注册账号")
        print("  → https://dashboard.cpolar.com/register")
        print("  → 用微信/邮箱注册即可")
        print()
        print("  第3步：登录客户端并启动隧道")
        print("  → 双击 cpolar.exe")
        print("  → 用刚才注册的账号登录")
        print("  → 执行命令:")
        print()
        print("      cpolar http 5000")
        print()
        print("  第4步：复制公网地址")
        print("  → 终端会显示 https://xxx.cpolar.io")
        print("  → 这个地址就是你的公网网址")
        print("  → 发到微信/QQ，任何人都能访问")
        print()
        print("  ⚠️  注意：你的电脑要保持开机，窗口不能关")
        print()
        input("  按回车返回菜单...")
        print()

    elif choice == '2':
        print()
        print("=" * 55)
        print("  方案二: Render 免费云托管")
        print("=" * 55)
        print()
        print("  Render 在国外，国内访问可能有点慢")
        print("  但优点是24小时在线，不用开自己电脑")
        print()
        print("  📋 部署步骤：")
        print("  ─────────────────────────────────────────")
        print("  第1步：把代码推到 GitHub")
        print()
        print("     # 在项目目录下执行:")
        print("     git init")
        print("     git add .")
        print("     git commit -m 'first commit'")
        print("     # 在 github.com 新建仓库后:")
        print("     git remote add origin https://github.com/你的名字/仓库名.git")
        print("     git push -u origin main")
        print()
        print("  第2步：注册 Render")
        print("  → https://render.com")
        print("  → 用 GitHub 登录")
        print()
        print("  第3步：创建 Web Service")
        print("  → 点击 New + → Web Service")
        print("  → 连接你的 GitHub 仓库")
        print("  → Start Command 填: python app.py")
        print("  → 点击 Create")
        print()
        print("  第4步：等2分钟")
        print("  → 自动生成 https://你的项目.onrender.com")
        print("  → 这就是你的公网地址")
        print()
        input("  按回车返回菜单...")
        print()

    elif choice == '3':
        print()
        print("=" * 55)
        print("  方案三: PythonAnywhere 免费托管")
        print("=" * 55)
        print()
        print("  📋 部署步骤：")
        print("  ─────────────────────────────────────────")
        print("  第1步：注册 https://www.pythonanywhere.com")
        print("  第2步：Dashboard → Web → Add a new web app")
        print("  第3步：选择 Flask → 选 Python 3.12")
        print("  第4步：Files tab → 上传项目文件")
        print("  第5步：Web tab → Reload")
        print("  第6步：生成 https://你的账号.pythonanywhere.com")
        print()
        input("  按回车返回菜单...")
        print()

    elif choice == '4':
        print()
        print("=" * 55)
        print("  局域网模式 (同WiFi可访问)")
        print("=" * 55)
        print()
        print(f"  你的局域网地址：http://192.168.2.28:5000")
        print()
        print("  和你在同一个WiFi下的同学：")
        print("  → 浏览器打开上面地址即可")
        print("  → 手机需要连同一个WiFi")
        print()
        print("  ❌ 不在同一网络的人无法访问")
        print("  ✅ 如果用上面的方案一/二/三，全球都能访问")
        print()
        input("  按回车返回菜单...")
        print()

    elif choice == '0':
        print()
        print("  服务器仍在后台运行")
        print(f"  本地: http://127.0.0.1:5000")
        print(f"  同WiFi: http://192.168.2.28:5000")
        print()
        print("  下次需要公开发布，再次运行:")
        print("    python deploy.py")
        print()
        break

    else:
        print("  无效输入，请输入 0-4")
        print()

# 保持服务器运行
try:
    while True:
        time.sleep(10)
except KeyboardInterrupt:
    print("\n  服务已停止")
