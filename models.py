#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
高中物理好题分享网站 — 数据库模型
===================================
所有数据表定义，包含：
- User: 用户（学生/审核员/管理员）
- Chapter: 教材章节层级（必修× → 第×章 → 节）
- Category: 知识点分类（力学/电磁学/热学/光学/原子物理）
- Question: 题目（含题型/难度/选项/图片/LaTeX/答案/解析）
- QuestionImage: 题图
- Comment: 评论（需审核）
- Favorite: 收藏
- Exam: 套卷（模拟卷/真题卷）
- ExamQuestion: 套卷-题目关联
- UploadRequest: PDF上传审核
- Feedback: 留言反馈
- SiteVisit: 访问统计
"""

from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import json

db = SQLAlchemy()


# ==================== 用户 ====================

class User(UserMixin, db.Model):
    """用户表 — role: student 学生 / reviewer 审核员 / admin 管理员"""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    email = db.Column(db.String(100))
    nickname = db.Column(db.String(50), default='')        # 显示昵称
    avatar = db.Column(db.String(200), default='default.png')
    role = db.Column(db.String(20), default='student')      # student / reviewer / admin
    bio = db.Column(db.String(200), default='')
    school = db.Column(db.String(100), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # 关系 — 明确指定外键以解决多FK路径问题
    questions = db.relationship('Question', backref='author', lazy='dynamic',
                                foreign_keys='Question.uploader_id')
    comments = db.relationship('Comment', backref='author', lazy='dynamic',
                               foreign_keys='Comment.user_id')
    feedbacks = db.relationship('Feedback', backref='author', lazy='dynamic',
                                foreign_keys='Feedback.user_id')
    favorites = db.relationship('Favorite', backref='user', lazy='dynamic',
                                foreign_keys='Favorite.user_id')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_reviewer(self):
        return self.role in ('reviewer', 'admin')

    def is_admin(self):
        return self.role == 'admin'

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'nickname': self.nickname or self.username,
            'role': self.role,
            'school': self.school,
            'bio': self.bio,
            'created_at': self.created_at.strftime('%Y-%m-%d') if self.created_at else ''
        }


# ==================== 知识点分类 ====================

class Category(db.Model):
    """知识点大分类 — 力学 / 电磁学 / 热学 / 光学 / 原子物理 / 实验"""
    __tablename__ = 'categories'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    # type: topic 专题 / mock 模拟题 / gaokao 高考真题
    main_type = db.Column(db.String(20), default='topic')
    icon = db.Column(db.String(50), default='book')
    description = db.Column(db.String(500), default='')
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    questions = db.relationship('Question', backref='category', lazy='dynamic')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'icon': self.icon,
            'description': self.description,
            'sort_order': self.sort_order,
            'count': self.questions.filter_by(status='approved').count()
        }


# ==================== 题目 ====================

class Question(db.Model):
    """题目主表"""
    __tablename__ = 'questions'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)

    # 题型: 单选 / 多选 / 实验 / 计算
    question_type = db.Column(db.String(20), default='单选')

    # 难度: 1基础 / 2中档 / 3压轴
    difficulty_level = db.Column(db.Integer, default=1)

    # 所属分类与章节
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=True)

    # 题目来源
    source_type = db.Column(db.String(50), default='')     # 高考真题/名校模考/经典母题
    source = db.Column(db.String(200), default='')          # 具体来源描述

    # 题干内容（支持LaTeX，使用 $$ 包裹公式）
    content = db.Column(db.Text, nullable=False)

    # 选项（JSON字符串: {"A":"...","B":"...","C":"...","D":"..."}）
    options = db.Column(db.Text, default='')

    # 题图路径（逗号分隔多张）
    images = db.Column(db.String(500), default='')

    # 答案与解析
    answer = db.Column(db.Text, default='')                 # 标准答案
    solution = db.Column(db.Text, default='')               # 详细解析（含易错点）
    answer_visible = db.Column(db.Boolean, default=False)   # 是否公开答案

    # 状态
    status = db.Column(db.String(20), default='approved')   # pending / approved / rejected
    uploader_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    review_comment = db.Column(db.String(500), default='')

    # 统计
    download_count = db.Column(db.Integer, default=0)
    view_count = db.Column(db.Integer, default=0)
    favorite_count = db.Column(db.Integer, default=0)
    is_pinned = db.Column(db.Boolean, default=False)

    # 时间
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    comments = db.relationship('Comment', backref='question', lazy='dynamic',
                               order_by='Comment.created_at')
    images_rel = db.relationship('QuestionImage', backref='question', lazy='dynamic',
                                 order_by='QuestionImage.sort_order')
    favorites_rel = db.relationship('Favorite', backref='question', lazy='dynamic')

    def get_options_dict(self):
        """解析选项JSON为字典"""
        if not self.options:
            return {}
        try:
            return json.loads(self.options)
        except:
            return {}

    def get_images_list(self):
        """获取图片路径列表"""
        if not self.images:
            return []
        return [x.strip() for x in self.images.split(',') if x.strip()]

    def has_options(self):
        return self.question_type in ('单选', '多选')

    # 向后兼容 — 模板同时支持 difficulty 和 difficulty_level
    @property
    def difficulty(self):
        return self.difficulty_level

    @property
    def option_a(self):
        return self.get_options_dict().get('A', '')

    @property
    def option_b(self):
        return self.get_options_dict().get('B', '')

    @property
    def option_c(self):
        return self.get_options_dict().get('C', '')

    @property
    def option_d(self):
        return self.get_options_dict().get('D', '')

    def display_images(self):
        """返回可迭代的图片对象列表（模板使用）"""
        return [{'url': f'/static/uploads/questions/{img.filename}',
                 'caption': img.caption}
                for img in self.images_rel.all()]

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'question_type': self.question_type,
            'difficulty_level': self.difficulty_level,
            'category_id': self.category_id,
            'category_name': self.category.name if self.category else '',
            'source_type': self.source_type,
            'source': self.source,
            'has_options': self.has_options(),
            'has_answer': bool(self.answer and self.answer_visible),
            'has_solution': bool(self.solution and self.answer_visible),
            'status': self.status,
            'author': self.author.username if self.author else '匿名',
            'download_count': self.download_count,
            'view_count': self.view_count,
            'favorite_count': self.favorite_count,
            'comment_count': self.comments.filter_by(is_approved=True).count(),
            'is_pinned': self.is_pinned,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else '',
        }

    def to_full_dict(self):
        result = self.to_dict()
        result['content'] = self.content
        result['options'] = self.get_options_dict()
        result['images'] = self.get_images_list()
        result['answer'] = self.answer if self.answer_visible else ''
        result['solution'] = self.solution if self.answer_visible else ''
        result['all_images'] = [img.to_dict() for img in self.images_rel.all()]
        return result


# ==================== 题图 ====================

class QuestionImage(db.Model):
    """题目图片"""
    __tablename__ = 'question_images'

    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False)
    filename = db.Column(db.String(200), nullable=False)       # 文件名
    original_name = db.Column(db.String(200), default='')      # 原始文件名
    caption = db.Column(db.String(200), default='')            # 图注
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'url': f'/static/uploads/questions/{self.filename}',
            'caption': self.caption,
        }


# ==================== 评论 ====================

class Comment(db.Model):
    """
    评论表
    - 游客可用nickname评论（user_id=null, is_guest=True）
    - 所有评论需审核（is_approved=False 为待审核）
    """
    __tablename__ = 'comments'

    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    nickname = db.Column(db.String(50), default='')            # 游客昵称
    content = db.Column(db.Text, nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('comments.id'), nullable=True)
    is_guest = db.Column(db.Boolean, default=False)            # 是否游客
    is_approved = db.Column(db.Boolean, default=False)         # 是否审核通过
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    replies = db.relationship('Comment', backref=db.backref('parent', remote_side=[id]),
                              lazy='dynamic')

    def get_author_name(self):
        if self.is_guest:
            return self.nickname or '匿名同学'
        return self.author.nickname or self.author.username if self.author else '已注销'

    def to_dict(self):
        return {
            'id': self.id,
            'question_id': self.question_id,
            'user': self.get_author_name(),
            'content': self.content,
            'parent_id': self.parent_id,
            'is_approved': self.is_approved,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else '',
        }


# ==================== 收藏 ====================

class Favorite(db.Model):
    """用户收藏"""
    __tablename__ = 'favorites'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint('user_id', 'question_id'),)


# ==================== 套卷 ====================

class Exam(db.Model):
    """
    套卷
    type: mock 模拟卷 / gaokao 真题卷
    """
    __tablename__ = 'exams'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    type = db.Column(db.String(20), default='mock')        # mock / gaokao
    year = db.Column(db.String(20), default='')             # 年份
    province = db.Column(db.String(50), default='')         # 省份/卷别
    total_score = db.Column(db.Integer, default=100)
    difficulty = db.Column(db.Integer, default=2)
    description = db.Column(db.Text, default='')
    download_count = db.Column(db.Integer, default=0)
    is_published = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    questions = db.relationship('ExamQuestion', backref='exam', lazy='dynamic',
                                order_by='ExamQuestion.sort_order')

    def question_count(self):
        return self.questions.count()

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'type': self.type,
            'year': self.year,
            'province': self.province,
            'difficulty': self.difficulty,
            'description': self.description,
            'question_count': self.question_count(),
            'download_count': self.download_count,
            'created_at': self.created_at.strftime('%Y-%m-%d') if self.created_at else '',
        }


class ExamQuestion(db.Model):
    """套卷-题目关联"""
    __tablename__ = 'exam_questions'

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exams.id'), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False)
    sort_order = db.Column(db.Integer, default=0)      # 题号
    score = db.Column(db.Integer, default=0)            # 分值

    question = db.relationship('Question', foreign_keys=[question_id])


# ==================== 上传审核请求 ====================

class UploadRequest(db.Model):
    """PDF上传审核请求"""
    __tablename__ = 'upload_requests'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    filename = db.Column(db.String(200), default='')     # 原始PDF文件名
    status = db.Column(db.String(20), default='pending')  # pending / processing / approved / rejected
    total_questions = db.Column(db.Integer, default=0)
    parsed_questions = db.Column(db.Integer, default=0)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    review_comment = db.Column(db.String(500), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)

    uploader = db.relationship('User', foreign_keys=[user_id], backref='upload_requests')
    reviewer = db.relationship('User', foreign_keys=[reviewer_id], backref='reviewed_requests')

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'filename': self.filename,
            'uploader': self.uploader.username if self.uploader else '匿名',
            'total_questions': self.total_questions,
            'parsed_questions': self.parsed_questions,
            'status': self.status,
            'review_comment': self.review_comment,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else '',
        }


# ==================== 留言反馈 ====================

class Feedback(db.Model):
    """留言反馈"""
    __tablename__ = 'feedbacks'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    subject = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    reply = db.Column(db.Text, default='')
    is_read = db.Column(db.Boolean, default=False)
    is_public = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'user': self.author.username if self.author else '匿名',
            'subject': self.subject,
            'content': self.content,
            'reply': self.reply,
            'is_read': self.is_read,
            'is_public': self.is_public,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else '',
        }


# ==================== 访问统计 ====================

class SiteVisit(db.Model):
    """网站每日访问统计"""
    __tablename__ = 'site_visits'

    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False, unique=True)
    count = db.Column(db.Integer, default=0)
