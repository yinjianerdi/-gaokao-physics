#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
高中物理好题分享网站 — 一键启动脚本
=====================================
双击运行或在终端执行: python start.py
"""

import os
import sys
import subprocess
import importlib
import webbrowser
import time


def check_and_install_deps():
    """检查并安装依赖"""
    required = [
        'flask',
        'flask_login',
        'flask_sqlalchemy',
        'werkzeug',
        'pdfplumber',
        'pypdfium2',
        'PIL',
    ]
    missing = []
    for package in required:
        try:
            importlib.import_module(package)
        except ImportError:
            missing.append(package)

    if missing:
        print(f"[安装] 正在安装缺失的依赖: {', '.join(missing)}")
        packages_map = {
            'flask': 'flask',
            'flask_login': 'flask-login',
            'flask_sqlalchemy': 'flask-sqlalchemy',
            'werkzeug': 'Werkzeug',
            'pdfplumber': 'pdfplumber',
            'pypdfium2': 'pypdfium2',
            'PIL': 'Pillow',
        }
        to_install = [packages_map.get(p, p) for p in missing]
        try:
            subprocess.check_call(
                [sys.executable, '-m', 'pip', 'install'] + to_install,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            print("[OK] 依赖安装成功！")
        except Exception as e:
            print(f"⚠️  自动安装失败: {e}")
            print("  请手动运行: pip install " + ' '.join(to_install))


def main():
    print("=" * 55)
    print("  高中物理好题分享网站 — 启动中...")
    print("=" * 55)

    # 切换工作目录
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    # 检查依赖
    check_and_install_deps()

    # 导入并初始化数据库
    sys.path.insert(0, os.getcwd())
    from app import app, init_database
    init_database()

    # 打开浏览器
    def open_browser():
        time.sleep(1.5)
        webbrowser.open('http://127.0.0.1:5000')

    import threading
    threading.Thread(target=open_browser, daemon=True).start()

    print()
    print("  [OK] 启动成功！")
    print("  [Web] http://127.0.0.1:5000")
    print()
    print("  [账号] 管理员: 狗慕斯 / admin123")
    print("  [账号] 审核员: reviewer / reviewer123")
    print()
    print("  [提示] 按 Ctrl+C 停止服务器")
    print("=" * 55)
    print()

    # 启动 Flask
    from app import app
    app.run(debug=False, host='0.0.0.0', port=5000)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 已停止服务器")
        sys.exit(0)
