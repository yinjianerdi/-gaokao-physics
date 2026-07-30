#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量导入PDF题库脚本
====================
用法:
    python import_pdfs.py                                    # 导入默认路径的PDF
    python import_pdfs.py --path "C:/Users/.../错题"          # 指定文件夹
    python import_pdfs.py --file "C:/Users/.../力学.pdf"      # 单个PDF
    python import_pdfs.py --preview                           # 仅预览不导入
"""

import os
import sys
import json
import argparse

# 确保能找到项目模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import app, db, init_database
from models import Category, Question, QuestionImage
from pdf_parser import parse_pdf_to_questions, batch_import_from_folder


def get_category_map():
    """获取分类名称到ID的映射"""
    with app.app_context():
        return {cat.name: cat.id for cat in Category.query.all()}


def import_questions(questions_data):
    """将解析后的题目数据导入数据库"""
    with app.app_context():
        cat_map = get_category_map()
        count = 0

        for data in questions_data:
            # 查找对应分类
            cat_id = 1  # 默认力学
            content = data.get('content', '') + data.get('title', '')
            for cat_name, cid in cat_map.items():
                if cat_name in content:
                    cat_id = cid
                    break

            question = Question(
                title=data.get('title', '未命名题目')[:200],
                content=data.get('content', ''),
                category_id=cat_id,
                question_type=data.get('question_type', '单选'),
                difficulty_level=data.get('difficulty_level', 2),
                source_type=data.get('source_type', ''),
                source=data.get('source', ''),
                options=json.dumps(data.get('options', {}), ensure_ascii=False) if data.get('options') else '',
                answer=data.get('answer', ''),
                solution=data.get('solution', ''),
                answer_visible=bool(data.get('answer')),
                status='approved',
                reviewer_id=1,
            )
            db.session.add(question)
            db.session.flush()

            # 导入图片
            images = data.get('images', []) or data.get('image_paths', [])
            for i, img in enumerate(images):
                if isinstance(img, dict) and 'path' in img:
                    qimg = QuestionImage(
                        question_id=question.id,
                        filename=img['path'],
                        caption=img.get('caption', ''),
                        sort_order=i
                    )
                    db.session.add(qimg)

            count += 1
            if count % 10 == 0:
                print(f"  已导入 {count} 题...")

        db.session.commit()
        return count


def main():
    parser = argparse.ArgumentParser(description='批量导入PDF题目到数据库')
    parser.add_argument('--path', help='PDF文件夹路径（递归扫描）')
    parser.add_argument('--file', help='单个PDF文件路径')
    parser.add_argument('--preview', action='store_true', help='仅预览不导入')
    args = parser.parse_args()

    # 初始化数据库
    init_database()

    upload_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')
    os.makedirs(upload_dir, exist_ok=True)

    # 默认路径
    default_paths = [
        os.path.expanduser('~/Desktop/高中物理资料/错题'),
        os.path.expanduser('~/Desktop/高中物理资料/高三'),
    ]

    if args.file:
        print(f"\n📄 导入单个文件: {args.file}")
        questions = parse_pdf_to_questions(args.file, upload_dir)
    elif args.path:
        print(f"\n📁 导入文件夹: {args.path}")
        questions = batch_import_from_folder(args.path, upload_dir)
    else:
        print(f"\n📁 扫描默认路径...")
        questions = []
        for path in default_paths:
            if os.path.exists(path):
                print(f"  发现路径: {path}")
                result = batch_import_from_folder(path, upload_dir)
                questions.extend(result)

    if not questions:
        print("❌ 未找到任何可导入的题目")
        print()
        print("💡 提示: 可以手动指定路径")
        print("   python import_pdfs.py --path=\"C:/你的路径/高中物理资料\"")
        return

    print(f"\n{'='*50}")
    print(f"📊 解析结果: {len(questions)} 道题目")

    # 统计
    type_stats = {}
    for q in questions:
        t = q.get('question_type', '未知')
        type_stats[t] = type_stats.get(t, 0) + 1
    print("  题型分布:")
    for t, c in type_stats.items():
        print(f"    {t}: {c}题")

    if args.preview:
        print("\n🔍 预览模式 - 未导入数据库")
        print("  如需导入，去掉 --preview 参数重新运行")
        return

    confirm = input(f"\n💾 确认导入这 {len(questions)} 道题目到数据库？(y/n): ")
    if confirm.lower() != 'y':
        print("❌ 已取消")
        return

    count = import_questions(questions)
    print(f"\n✅ 成功导入 {count} 道题目到数据库！")
    print(f"🌐 启动网站查看: python start.py")


if __name__ == '__main__':
    main()
