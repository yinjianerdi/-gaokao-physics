#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据导出脚本：SQLite → JSON
=============================
将本地 SQLite 数据库的所有数据导出为 JSON 文件，
用于部署到 Zeabur 时导入 PostgreSQL。

使用方法:
  python export_data.py

输出: data/database_export.json (~2MB)
"""

import os
import sys
import json
from datetime import datetime

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())

from app import app, init_database
from models import db, User, Category, Question, QuestionImage, Comment, Favorite, Exam, ExamQuestion, Feedback, UploadRequest

def serialize(obj):
    """将数据库对象转为可 JSON 序列化的字典"""
    if obj is None:
        return None
    d = {}
    for col in obj.__table__.columns:
        val = getattr(obj, col.name)
        if isinstance(val, datetime):
            val = val.isoformat()
        d[col.name] = val
    return d

def export_data():
    with app.app_context():
        data = {
            'users': [serialize(u) for u in User.query.all()],
            'categories': [serialize(c) for c in Category.query.all()],
            'questions': [serialize(q) for q in Question.query.all()],
            'question_images': [serialize(i) for i in QuestionImage.query.all()],
            'comments': [serialize(c) for c in Comment.query.all()],
            'favorites': [serialize(f) for f in Favorite.query.all()],
            'exams': [serialize(e) for e in Exam.query.all()],
            'exam_questions': [serialize(eq) for eq in ExamQuestion.query.all()],
            'feedbacks': [serialize(fb) for fb in Feedback.query.all()],
            'upload_requests': [serialize(ur) for ur in UploadRequest.query.all()],
        }

        out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'database_export.json')
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        counts = {k: len(v) for k, v in data.items()}
        print(f"[OK] 导出完成！文件: {out_path}")
        print(f"     数据统计: {json.dumps(counts, ensure_ascii=False)}")

if __name__ == '__main__':
    # 不调用 init_database()，数据库已存在，直接导出
    export_data()
