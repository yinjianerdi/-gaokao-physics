#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
高中物理好题分享网站 — Flask主应用
===================================
功能：题库浏览、搜索、下载、评论、收藏、管理后台、PDF批量导入
运行：python app.py
"""

import os
import sys
import json
import io
import zipfile
import re
import uuid
import tempfile
from datetime import datetime, date, timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, render_template, request, redirect, url_for,
                   flash, jsonify, send_file, session, abort, send_from_directory)
from flask_login import (LoginManager, login_user, logout_user,
                         login_required, current_user)
from werkzeug.utils import secure_filename

from models import (db, User, Category, Question, QuestionImage,
                    Comment, Favorite, Exam, ExamQuestion, UploadRequest,
                    Feedback, SiteVisit)
from universities import UNIVERSITIES

# ==================== 校徽图标映射 ====================
import re
_icon_map = {}
try:
    _css_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'fc-icon', 'fcicon.css')
    _css = open(_css_path, 'r', encoding='utf-8').read()
    for _block in re.findall(r'/\*+[\s\S]*?\*+/', _css):
        if '= ' not in _block or 'content:' in _block: continue
        for _line in _block.split('\n'):
            _line = _line.strip().lstrip('/*').rstrip('*/').strip()
            _m = re.match(r'([^=]+?)\s*=\s*([a-z0-9_]+)', _line)
            if _m: _icon_map[_m.group(1).strip()] = _m.group(2).strip()
except: pass

def _merge_icon(u):
    u = dict(u)
    full = u.get('full', '')
    overrides = {'中国石油大学': 'upc'}  # 字体库中为"中国石油大学(华东)"
    u['logo_class'] = overrides.get(full, '') or _icon_map.get(full, '')
    return u

UNIVERSITIES_WITH_ICON = [_merge_icon(u) for u in UNIVERSITIES]

# ==================== 配置 ====================
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'physics-2026-gaokao-secret')
# Zeabur 通过 DATABASE_URL 环境变量提供 PostgreSQL 连接
# 本地开发回退到 SQLite
DATABASE_URL = os.environ.get('DATABASE_URL')
if DATABASE_URL:
    # Zeabur 的 DATABASE_URL 是 postgresql:// 开头
    # 确保使用 psycopg2 驱动
    if DATABASE_URL.startswith('postgres://'):
        DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql+psycopg2://', 1)
    elif 'postgresql' in DATABASE_URL and 'psycopg2' not in DATABASE_URL:
        DATABASE_URL = DATABASE_URL.replace('postgresql://', 'postgresql+psycopg2://', 1)
    app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'data', 'database.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

# 确保目录存在
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'], 'questions'), exist_ok=True)
os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'], 'pdfs'), exist_ok=True)
os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'), exist_ok=True)

db.init_app(app)

# 首次启动时自动初始化数据库
# 本地已有数据时跳过，Zeabur 首次部署时自动建表并导入
with app.app_context():
    try:
        init_database()
    except Exception:
        pass  # 数据库已有数据，跳过初始化

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录'


# ==================== 辅助函数 ====================

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash('需要管理员权限', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated


def reviewer_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_reviewer():
            flash('需要审核员权限', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated


def track_visit():
    """记录今日访问"""
    today = date.today()
    visit = SiteVisit.query.filter_by(date=today).first()
    if visit:
        visit.count += 1
    else:
        visit = SiteVisit(date=today, count=1)
        db.session.add(visit)
    db.session.commit()


# ==================== 首页 ====================

@app.route('/')
def index():
    track_visit()
    # 最新题目
    recent = Question.query.filter_by(status='approved')\
        .order_by(Question.is_pinned.desc(), Question.created_at.desc()).limit(8).all()
    # 分类统计
    categories = Category.query.order_by(Category.sort_order).all()
    # 套卷
    exams = Exam.query.filter_by(is_published=True).order_by(Exam.created_at.desc()).limit(4).all()
    # 统计数据
    stats = {
        'questions': Question.query.filter_by(status='approved').count(),
        'users': User.query.count(),
        'comments': Comment.query.filter_by(is_approved=True).count(),
        'exams': Exam.query.count(),
    }
    # 每日语录
    quotes = [
        '天道酬勤，厚德载物',
        '路漫漫其修远兮，吾将上下而求索',
        '天行健，君子以自强不息',
        '不积跬步，无以至千里',
        '宝剑锋从磨砺出，梅花香自苦寒来',
        '物理学的真正意义在于理解世界如何运转',
        '给我一个支点，我可以撬起整个地球',
        '世上无难事，只要肯登攀',
        '每一次努力，都是通往梦想的阶梯',
        '物理之美，在于用简洁的公式描述复杂的世界',
        '清华之路，始于足下',
        '所有成绩的取得，无不源于点滴日常的努力',
    ]
    import random
    quote = random.choice(quotes)

    # 高校按组分好
    uni_groups = {'C9': [], '985': [], '211': []}
    for u in UNIVERSITIES_WITH_ICON:
        uni_groups.setdefault(u.get('group', '211'), []).append(u)

    return render_template('index.html',
                         recent=recent,
                         categories=categories,
                         exams=exams,
                         stats=stats,
                         quote=quote,
                         universities=UNIVERSITIES_WITH_ICON,
                         uni_groups=uni_groups)


# ==================== 用户认证 ====================

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=bool(request.form.get('remember')))
            flash(f'欢迎回来，{user.nickname or user.username}！', 'success')
            return redirect(request.args.get('next') or url_for('index'))
        flash('用户名或密码错误', 'danger')
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        if not username or not password:
            flash('用户名和密码不能为空', 'danger')
            return render_template('register.html')
        if password != confirm:
            flash('两次密码不一致', 'danger')
            return render_template('register.html')
        if len(password) < 6:
            flash('密码至少6位', 'danger')
            return render_template('register.html')
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'danger')
            return render_template('register.html')
        user = User(username=username, nickname=username,
                    email=request.form.get('email', '').strip())
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        flash('注册成功！欢迎加入！', 'success')
        return redirect(url_for('index'))
    return render_template('register.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('已退出登录', 'info')
    return redirect(url_for('index'))


@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        current_user.nickname = request.form.get('nickname', current_user.nickname)
        current_user.email = request.form.get('email', '')
        current_user.school = request.form.get('school', '')
        current_user.bio = request.form.get('bio', '')
        db.session.commit()
        flash('个人资料已更新', 'success')
        return redirect(url_for('profile'))
    # 我的收藏
    favs = Favorite.query.filter_by(user_id=current_user.id)\
        .order_by(Favorite.created_at.desc()).all()
    fav_questions = [f.question for f in favs if f.question and f.question.status == 'approved']
    # 我的评论
    my_comments = Comment.query.filter_by(user_id=current_user.id)\
        .order_by(Comment.created_at.desc()).limit(20).all()
    return render_template('profile.html', favorites=fav_questions, my_comments=my_comments)


# ==================== 题库浏览 ====================

@app.route('/questions')
def questions():
    """题目列表 — 支持分类、题型、难度、排序、搜索"""
    category_id = request.args.get('category', type=int)
    q_type = request.args.get('qtype', '')       # 题型筛选
    diff = request.args.get('diff', type=int) or request.args.get('difficulty', type=int)
    sort = request.args.get('sort', 'latest')
    keyword = request.args.get('keyword', '').strip()
    page = request.args.get('page', 1, type=int)

    # 题型映射（支持英文URL参数 → 中文存库值）
    TYPE_MAP = {
        '': '', 'all': '',
        'single_choice': '单选', 'choice': '单选',
        'multi_choice': '多选',
        'experiment': '实验',
        'calculation': '计算', 'essay': '计算',
    }
    if q_type in TYPE_MAP:
        q_type = TYPE_MAP[q_type]

    query = Question.query.filter_by(status='approved')

    if category_id:
        query = query.filter_by(category_id=category_id)
    if q_type:
        query = query.filter_by(question_type=q_type)
    if diff:
        query = query.filter_by(difficulty_level=diff)
    if keyword:
        query = query.filter(
            Question.title.contains(keyword) | Question.content.contains(keyword)
        )

    if sort == 'popular':
        query = query.order_by(Question.download_count.desc(), Question.created_at.desc())
    elif sort == 'hardest':
        query = query.order_by(Question.difficulty_level.desc(), Question.created_at.desc())
    else:
        query = query.order_by(Question.is_pinned.desc(), Question.created_at.desc())

    pagination = query.paginate(page=page, per_page=20, error_out=False)
    categories = Category.query.order_by(Category.sort_order).all()

    return render_template('questions.html',
                         questions=pagination.items,
                         categories=categories,
                         pagination=pagination,
                         current_category=category_id,
                         current_type=q_type,
                         current_diff=diff,
                         current_sort=sort,
                         keyword=keyword)


@app.route('/question/<int:id>')
def question_detail(id):
    """题目详情页"""
    question = Question.query.get_or_404(id)
    if question.status != 'approved':
        if not current_user.is_authenticated or not current_user.is_reviewer():
            flash('题目不存在或正在审核中', 'danger')
            return redirect(url_for('questions'))

    question.view_count += 1
    db.session.commit()

    # 审核通过的评论
    comments = Comment.query.filter_by(question_id=id, parent_id=None, is_approved=True)\
        .order_by(Comment.created_at.desc()).all()

    # 同类推荐
    related = Question.query.filter_by(category_id=question.category_id, status='approved')\
        .filter(Question.id != id)\
        .order_by(Question.download_count.desc()).limit(5).all()

    # 是否已收藏
    is_fav = False
    if current_user.is_authenticated:
        is_fav = Favorite.query.filter_by(
            user_id=current_user.id, question_id=id).first() is not None

    return render_template('question.html',
                         question=question,
                         comments=comments,
                         related=related,
                         is_favorited=is_fav)


# ==================== 评论 ====================

@app.route('/question/<int:id>/comment', methods=['POST'])
def add_comment(id):
    """发表评论 — 游客也可评论（需审核）"""
    question = Question.query.get_or_404(id)
    content = request.form.get('content', '').strip()
    parent_id = request.form.get('parent_id', type=int)

    if not content:
        flash('评论不能为空', 'danger')
        return redirect(url_for('question_detail', id=id))

    if current_user.is_authenticated:
        comment = Comment(
            question_id=id,
            user_id=current_user.id,
            content=content,
            parent_id=parent_id,
            is_guest=False,
            is_approved=current_user.is_reviewer()  # 审核员直接通过
        )
    else:
        nickname = request.form.get('nickname', '').strip() or '匿名同学'
        comment = Comment(
            question_id=id,
            content=content,
            parent_id=parent_id,
            nickname=nickname,
            is_guest=True,
            is_approved=False   # 游客评论需审核
        )

    db.session.add(comment)
    db.session.commit()

    if comment.is_approved:
        flash('评论发表成功！', 'success')
    else:
        flash('评论已提交，等待管理员审核后展示', 'info')
    return redirect(url_for('question_detail', id=id))


@app.route('/admin/comment/<int:id>/approve', methods=['POST'])
@login_required
@reviewer_required
def approve_comment(id):
    comment = Comment.query.get_or_404(id)
    comment.is_approved = True
    db.session.commit()
    return jsonify({'success': True})


@app.route('/admin/comment/<int:id>/delete', methods=['POST'])
@login_required
@reviewer_required
def delete_comment(id):
    comment = Comment.query.get_or_404(id)
    db.session.delete(comment)
    db.session.commit()
    flash('评论已删除', 'success')
    return redirect(url_for('admin_dashboard', tab='comments'))


# ==================== 收藏 ====================

@app.route('/api/favorite/<int:id>/toggle', methods=['POST'])
@login_required
def toggle_favorite(id):
    question = Question.query.get_or_404(id)
    fav = Favorite.query.filter_by(user_id=current_user.id, question_id=id).first()
    if fav:
        db.session.delete(fav)
        question.favorite_count = max(0, question.favorite_count - 1)
        db.session.commit()
        return jsonify({'success': True, 'favorited': False})
    else:
        fav = Favorite(user_id=current_user.id, question_id=id)
        db.session.add(fav)
        question.favorite_count += 1
        db.session.commit()
        return jsonify({'success': True, 'favorited': True})


# ==================== 下载 ====================

def generate_question_text(question):
    """生成题目文本（用于下载）"""
    lines = []
    lines.append(f"【题目】{question.title}")
    lines.append(f"【题型】{question.question_type}")
    lines.append(f"【难度】{['基础','中档','压轴'][min(question.difficulty_level-1,2)]}")
    lines.append(f"【来源】{question.source or '未知'}")
    lines.append("")
    lines.append(question.content)
    if question.has_options():
        opts = question.get_options_dict()
        for k in ['A','B','C','D']:
            if k in opts:
                lines.append(f"  {k}. {opts[k]}")
    lines.append("")
    if question.answer_visible:
        lines.append(f"【答案】{question.answer}")
        if question.solution:
            lines.append(f"【解析】{question.solution}")
    lines.append("")
    lines.append("-" * 40)
    lines.append("")
    return '\n'.join(lines)


@app.route('/question/<int:id>/download')
def download_question(id):
    """下载单题（TXT格式）"""
    question = Question.query.get_or_404(id)
    question.download_count += 1
    db.session.commit()

    text = generate_question_text(question)
    text += f"\n来源: 高中物理好题分享网站\n下载时间: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}\n"

    safe_title = re.sub(r'[\\/:*?"<>|]', '', question.title)[:30]
    return send_file(
        io.BytesIO(text.encode('utf-8')),
        mimetype='text/plain; charset=utf-8',
        as_attachment=True,
        download_name=f'物理_{safe_title}.txt'
    )


@app.route('/questions/download-all')
def download_all_questions():
    """下载全部已审核题目"""
    questions = Question.query.filter_by(status='approved').all()
    lines = ["=" * 60, "  高中物理好题分享网站 - 全部题目",
             f"  导出时间: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}",
             f"  共 {len(questions)} 题", "=" * 60, ""]
    for i, q in enumerate(questions, 1):
        lines.append(f"\n--- 第{i}题 ---\n")
        lines.append(generate_question_text(q))
    text = '\n'.join(lines)

    return send_file(
        io.BytesIO(text.encode('utf-8')),
        mimetype='text/plain; charset=utf-8',
        as_attachment=True,
        download_name='高中物理好题集.txt'
    )


def generate_pdf_from_text(text, title):
    """简易PDF生成（使用reportlab，若不可用则回退到TXT）"""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4,
                               topMargin=20*mm, bottomMargin=20*mm,
                               leftMargin=20*mm, rightMargin=20*mm)

        # 中文字体注册
        font_paths = [
            'C:/Windows/Fonts/simsun.ttc',
            'C:/Windows/Fonts/msyh.ttc',
            '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
        ]
        font_registered = False
        for fp in font_paths:
            if os.path.exists(fp):
                try:
                    pdfmetrics.registerFont(TTFont('CNFont', fp))
                    font_registered = True
                    break
                except:
                    continue

        styles = getSampleStyleSheet()
        if font_registered:
            styles['Normal'].fontName = 'CNFont'
            styles['Title'].fontName = 'CNFont'

        story = []
        for line in text.split('\n'):
            if line.strip():
                story.append(Paragraph(line.replace('\n', '<br/>'), styles['Normal']))
            else:
                story.append(Spacer(1, 6))

        doc.build(story)
        buf.seek(0)
        return buf
    except ImportError:
        return None


@app.route('/questions/download-pdf')
def download_all_pdf():
    """下载全部题目为PDF"""
    questions = Question.query.filter_by(status='approved').all()
    lines = [f"高中物理好题分享网站 - 全部题目 ({len(questions)}题)", ""]
    for i, q in enumerate(questions, 1):
        lines.append(f"第{i}题：{q.title}")
        lines.append(q.content)
        if q.answer_visible:
            lines.append(f"答案：{q.answer}")
        lines.append("---")
    text = '\n'.join(lines)

    pdf_buf = generate_pdf_from_text(text, '高中物理好题集')
    if pdf_buf:
        return send_file(pdf_buf, mimetype='application/pdf',
                        as_attachment=True, download_name='高中物理好题集.pdf')
    # 回退到TXT
    return download_all_questions()


@app.route('/exam/<int:id>/download')
def download_exam(id):
    """下载套卷"""
    exam = Exam.query.get_or_404(id)
    eqs = ExamQuestion.query.filter_by(exam_id=id).order_by(ExamQuestion.sort_order).all()

    lines = [f"{exam.name}", f"{exam.year} {exam.province}",
             f"共 {len(eqs)} 题", "=" * 50, ""]
    for eq in eqs:
        q = eq.question
        if q and q.status == 'approved':
            lines.append(generate_question_text(q))

    text = '\n'.join(lines)
    safe_name = re.sub(r'[\\/:*?"<>|]', '', exam.name)[:30]
    return send_file(
        io.BytesIO(text.encode('utf-8')),
        mimetype='text/plain; charset=utf-8',
        as_attachment=True,
        download_name=f'{safe_name}.txt'
    )


# ==================== 上传题目 ====================

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        category_id = request.form.get('category_id', type=int)
        q_type = request.form.get('question_type', '单选')
        diff = request.form.get('difficulty_level', type=int) or request.form.get('difficulty', type=int) or 1
        source_type = request.form.get('source_type', '').strip()
        source = request.form.get('source', '').strip()
        answer = request.form.get('answer', '').strip()
        solution = request.form.get('solution', '').strip()

        # 题型映射（接受英文/中文）
        TYPE_MAP = {
            'single_choice': '单选', 'choice': '单选', '单选': '单选',
            'multi_choice': '多选', '多选': '多选',
            'experiment': '实验', '实验': '实验',
            'calculation': '计算', 'essay': '计算', '计算': '计算',
        }
        if q_type in TYPE_MAP:
            q_type = TYPE_MAP[q_type]

        # 选项
        options = {}
        for k in ['A','B','C','D']:
            v = request.form.get(f'option_{k}', '').strip()
            if v:
                options[k] = v

        if not title or not content or not category_id:
            flash('标题、内容和分类不能为空', 'danger')
            return redirect(url_for('upload'))

        is_reviewer = current_user.is_reviewer()

        # 创建题目
        question = Question(
            title=title, content=content,
            category_id=category_id,
            question_type=q_type,
            difficulty_level=diff,
            source_type=source_type, source=source,
            options=json.dumps(options, ensure_ascii=False) if options else '',
            answer=answer, solution=solution,
            answer_visible=is_reviewer and bool(answer),
            status='approved' if is_reviewer else 'pending',
            uploader_id=current_user.id,
        )
        db.session.add(question)
        db.session.commit()
        flash('题目上传成功！' if is_reviewer else '上传成功，等待审核', 'success')
        return redirect(url_for('question_detail', id=question.id))

    categories = Category.query.order_by(Category.sort_order).all()
    return render_template('upload.html', categories=categories)


# ==================== 套卷 ====================

@app.route('/exams')
def exams():
    """套卷列表"""
    exam_type = request.args.get('type', 'all')  # all / mock / gaokao
    page = request.args.get('page', 1, type=int)

    query = Exam.query.filter_by(is_published=True)
    if exam_type != 'all':
        query = query.filter_by(type=exam_type)

    pagination = query.order_by(Exam.created_at.desc()).paginate(page=page, per_page=12, error_out=False)
    return render_template('exams.html', exams=pagination.items, pagination=pagination, current_type=exam_type)


@app.route('/exam/<int:id>')
def exam_detail(id):
    """套卷详情"""
    exam = Exam.query.get_or_404(id)
    eqs = ExamQuestion.query.filter_by(exam_id=id).order_by(ExamQuestion.sort_order).all()
    questions = [(eq.sort_order, eq.question, eq.score) for eq in eqs if eq.question]
    return render_template('exam_detail.html', exam=exam, questions=questions)


# ==================== 答案页面 ====================

@app.route('/answers')
def answers():
    """答案列表 — 仅展示已发布答案的题目"""
    category_id = request.args.get('category', type=int)
    page = request.args.get('page', 1, type=int)

    query = Question.query.filter_by(status='approved', answer_visible=True)
    if category_id:
        query = query.filter_by(category_id=category_id)

    pagination = query.order_by(Question.updated_at.desc())\
        .paginate(page=page, per_page=20, error_out=False)
    categories = Category.query.order_by(Category.sort_order).all()

    return render_template('answers.html',
                         questions=pagination.items,
                         categories=categories,
                         pagination=pagination)


# ==================== 留言信箱 ====================

@app.route('/mailbox', methods=['GET', 'POST'])
def mailbox():
    if request.method == 'POST':
        subject = request.form.get('subject', '').strip()
        content = request.form.get('content', '').strip()
        if not subject or not content:
            flash('主题和内容不能为空', 'danger')
            return redirect(url_for('mailbox'))
        feedback = Feedback(
            user_id=current_user.id if current_user.is_authenticated else None,
            subject=subject, content=content,
            is_public=request.form.get('is_public') == 'on'
        )
        db.session.add(feedback)
        db.session.commit()
        flash('留言已提交，感谢反馈！', 'success')
        return redirect(url_for('mailbox'))

    public = Feedback.query.filter_by(is_public=True)\
        .order_by(Feedback.created_at.desc()).limit(20).all()
    return render_template('mailbox.html', feedbacks=public)


@app.route('/mailbox/reply/<int:id>', methods=['POST'])
@login_required
@admin_required
def reply_feedback(id):
    fb = Feedback.query.get_or_404(id)
    fb.reply = request.form.get('reply', '').strip()
    fb.is_read = True
    db.session.commit()
    flash('回复成功', 'success')
    return redirect(url_for('admin_dashboard', tab='feedbacks'))


# ==================== 资料下载页 ====================

@app.route('/downloads')
def downloads():
    """资料下载中心"""
    exams = Exam.query.filter_by(is_published=True).order_by(Exam.created_at.desc()).all()
    total = Question.query.filter_by(status='approved').count()
    return render_template('downloads.html', exams=exams, total=total)


# ==================== 管理后台 ====================

@app.route('/admin')
@login_required
@reviewer_required
def admin_dashboard():
    tab = request.args.get('tab', 'dashboard')

    # 统计数据
    stats = {
        'total_questions': Question.query.count(),
        'approved': Question.query.filter_by(status='approved').count(),
        'pending': Question.query.filter_by(status='pending').count(),
        'total_users': User.query.count(),
        'total_comments': Comment.query.count(),
        'pending_comments': Comment.query.filter_by(is_approved=False).count(),
        'pending_uploads': UploadRequest.query.filter_by(status='pending').count(),
        'feedbacks': Feedback.query.count(),
    }

    pending_qs = Question.query.filter_by(status='pending')\
        .order_by(Question.created_at.desc()).all() if tab in ('dashboard', 'pending') else []
    pending_comments = Comment.query.filter_by(is_approved=False)\
        .order_by(Comment.created_at.desc()).all() if tab in ('dashboard', 'comments') else []
    feedbacks = Feedback.query.order_by(Feedback.is_read.asc(), Feedback.created_at.desc()).all() \
        if tab == 'feedbacks' else []
    users = User.query.order_by(User.created_at.desc()).all() if tab == 'users' and current_user.is_admin() else []
    all_questions = Question.query.order_by(Question.created_at.desc()).all() if tab == 'questions' else []
    upload_requests = UploadRequest.query.order_by(UploadRequest.created_at.desc()).all() \
        if tab == 'uploads' else []
    exams_list = Exam.query.order_by(Exam.created_at.desc()).all() if tab == 'exams' else []

    return render_template('admin.html',
                         tab=tab, stats=stats,
                         pending_questions=pending_qs,
                         pending_comments=pending_comments,
                         feedbacks=feedbacks,
                         users=users,
                         questions=all_questions,
                         upload_requests=upload_requests,
                         exams=exams_list)


@app.route('/admin/question/<int:id>/approve', methods=['POST'])
@login_required
@reviewer_required
def approve_question(id):
    q = Question.query.get_or_404(id)
    q.status = 'approved'
    q.reviewer_id = current_user.id
    q.review_comment = request.form.get('review_comment', '')
    db.session.commit()
    flash('题目已通过审核', 'success')
    return redirect(url_for('admin_dashboard', tab='pending'))


@app.route('/admin/question/<int:id>/reject', methods=['POST'])
@login_required
@reviewer_required
def reject_question(id):
    q = Question.query.get_or_404(id)
    q.status = 'rejected'
    q.reviewer_id = current_user.id
    q.review_comment = request.form.get('review_comment', '')
    db.session.commit()
    flash('题目已拒绝', 'warning')
    return redirect(url_for('admin_dashboard', tab='pending'))


@app.route('/admin/question/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@reviewer_required
def edit_question(id):
    q = Question.query.get_or_404(id)
    if request.method == 'POST':
        q.title = request.form.get('title', q.title)
        q.content = request.form.get('content', q.content)
        q.category_id = request.form.get('category_id', type=int) or q.category_id
        q.question_type = request.form.get('question_type', q.question_type)
        q.difficulty_level = request.form.get('difficulty_level', type=int) or q.difficulty_level
        q.source_type = request.form.get('source_type', '')
        q.source = request.form.get('source', '')

        # 选项
        options = {}
        for k in ['A','B','C','D']:
            v = request.form.get(f'option_{k}', '').strip()
            if v:
                options[k] = v
        q.options = json.dumps(options, ensure_ascii=False) if options else ''

        # 仅管理员可修改答案
        if current_user.is_admin():
            q.answer = request.form.get('answer', q.answer)
            q.solution = request.form.get('solution', q.solution)

        q.answer_visible = request.form.get('answer_visible') == 'on'
        db.session.commit()
        flash('题目已更新', 'success')
        return redirect(url_for('question_detail', id=id))

    categories = Category.query.order_by(Category.sort_order).all()
    return render_template('edit_question.html', question=q, categories=categories)


@app.route('/admin/question/<int:id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_question(id):
    q = Question.query.get_or_404(id)
    db.session.delete(q)
    db.session.commit()
    flash('题目已删除', 'success')
    return redirect(url_for('admin_dashboard', tab='questions'))


@app.route('/admin/user/<int:id>/set-role', methods=['POST'])
@login_required
@admin_required
def set_user_role(id):
    user = User.query.get_or_404(id)
    role = request.form.get('role', 'student')
    if role in ('student', 'reviewer', 'admin'):
        user.role = role
        db.session.commit()
        flash(f'已设置 {user.username} 为 {role}', 'success')
    return redirect(url_for('admin_dashboard', tab='users'))


# ==================== PDF上传与解析 ====================

@app.route('/admin/pdf-upload', methods=['POST'])
@login_required
@admin_required
def upload_pdf():
    """上传PDF并自动解析入库"""
    if 'pdf_file' not in request.files:
        flash('请选择PDF文件', 'danger')
        return redirect(url_for('admin_dashboard', tab='uploads'))

    file = request.files['pdf_file']
    if not file or not file.filename.lower().endswith('.pdf'):
        flash('请上传PDF文件', 'danger')
        return redirect(url_for('admin_dashboard', tab='uploads'))

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], 'pdfs', filename)
    file.save(filepath)

    # 创建上传记录
    req = UploadRequest(
        user_id=current_user.id,
        title=filename,
        filename=filename,
        status='processing'
    )
    db.session.add(req)
    db.session.commit()

    # 异步解析（实际是同步，但标记为processing）
    try:
        from pdf_parser import parse_pdf_to_questions
        questions_data = parse_pdf_to_questions(filepath, app.config['UPLOAD_FOLDER'])
        req.total_questions = len(questions_data)
        req.parsed_questions = 0

        for data in questions_data:
            question = Question(
                title=data.get('title', filename)[:200],
                content=data.get('content', ''),
                category_id=request.form.get('category_id', type=int) or 1,
                question_type=data.get('question_type', '单选'),
                difficulty_level=data.get('difficulty_level', 1),
                source_type=data.get('source_type', ''),
                source=data.get('source', filename),
                options=json.dumps(data.get('options', {}), ensure_ascii=False) if data.get('options') else '',
                answer=data.get('answer', ''),
                solution=data.get('solution', ''),
                answer_visible=bool(data.get('answer')),
                status='approved',
                uploader_id=current_user.id,
                reviewer_id=current_user.id,
            )
            db.session.add(question)
            db.session.flush()

            # 保存题图
            images = data.get('images', [])
            for i, img_data in enumerate(images):
                if isinstance(img_data, dict) and 'path' in img_data:
                    qimg = QuestionImage(
                        question_id=question.id,
                        filename=img_data['path'],
                        original_name=img_data.get('name', ''),
                        caption=img_data.get('caption', ''),
                        sort_order=i
                    )
                    db.session.add(qimg)

            req.parsed_questions += 1

        req.status = 'approved'
        req.review_comment = f'成功解析 {len(questions_data)} 道题目'
        db.session.commit()
        flash(f'成功解析PDF，导入 {len(questions_data)} 道题目！', 'success')

    except Exception as e:
        req.status = 'rejected'
        req.review_comment = f'解析失败: {str(e)}'
        db.session.commit()
        flash(f'PDF解析失败：{str(e)}', 'danger')

    return redirect(url_for('admin_dashboard', tab='uploads'))


# ==================== API ====================

@app.route('/api/stats')
def api_stats():
    """统计数据"""
    total = Question.query.filter_by(status='approved').count()
    users = User.query.count()
    comments = Comment.query.filter_by(is_approved=True).count()

    cat_stats = []
    for cat in Category.query.order_by(Category.sort_order).all():
        cnt = Question.query.filter_by(category_id=cat.id, status='approved').count()
        if cnt:
            cat_stats.append({'name': cat.name, 'count': cnt})

    week = []
    for i in range(7):
        d = date.today() - timedelta(days=i)
        v = SiteVisit.query.filter_by(date=d).first()
        week.append({'date': d.strftime('%m-%d'), 'count': v.count if v else 0})

    return jsonify({
        'total_questions': total, 'total_users': users,
        'total_comments': comments, 'category_stats': cat_stats,
        'week_visits': week
    })


@app.route('/api/search')
def api_search():
    """搜索API"""
    q = request.args.get('q', '').strip()
    if len(q) < 1:
        return jsonify({'results': []})
    questions = Question.query.filter(
        Question.status == 'approved',
        (Question.title.contains(q) | Question.content.contains(q))
    ).limit(15).all()
    return jsonify({'results': [q.to_dict() for q in questions]})


@app.route('/api/question/<int:id>/answer')
def api_answer(id):
    """获取答案"""
    q = Question.query.get_or_404(id)
    if not q.answer_visible:
        return jsonify({'success': False, 'message': '答案尚未发布'})
    return jsonify({
        'success': True,
        'answer': q.answer,
        'solution': q.solution,
        'title': q.title
    })


# ==================== 静态资源 ====================

@app.route('/static/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


# ==================== 错误处理 ====================

@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', error_code=404, error_message='页面未找到'), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', error_code=500, error_message='服务器内部错误'), 500


# ==================== 初始化 ====================

def init_database():
    """初始化数据库与默认数据"""
    with app.app_context():
        # 清理残留的事务状态（重要：避免重复运行报错）
        db.session.rollback()
        db.create_all()

        # 创建默认管理员
        if not User.query.filter_by(username='admin').first():
            admin = User(username='admin', nickname='管理员',
                        email='admin@physics.com', role='admin')
            admin.set_password('admin123')
            db.session.add(admin)

            reviewer = User(username='reviewer', nickname='审核员',
                          email='reviewer@physics.com', role='reviewer')
            reviewer.set_password('reviewer123')
            db.session.add(reviewer)
            db.session.commit()

        # 知识点分类
        if Category.query.count() == 0:
            cats = [
                ('力学', '力学基础', 'science'),
                ('运动学', '运动学基础', 'directions_run'),
                ('曲线运动', '抛体与圆周运动', 'loop'),
                ('相互作用', '力与平衡', 'balance'),
                ('牛顿运动定律', '牛顿三定律应用', 'bolt'),
                ('能量', '功和能', 'energy_savings_leaf'),
                ('动量', '动量定理与守恒', 'repeat'),
                ('电磁学', '电场与磁场', 'bolt'),
                ('恒定电流', '电路分析', 'electric_bolt'),
                ('电磁感应', '法拉第定律', 'waves'),
                ('交变电流', '交流电', 'sync'),
                ('热学', '分子动理论', 'thermostat'),
                ('光学', '几何与物理光学', 'light'),
                ('原子物理', '量子论与原子核', 'science'),
                ('实验', '物理实验', 'science'),
            ]
            for i, (name, desc, icon) in enumerate(cats):
                db.session.add(Category(name=name, icon=icon, description=desc, sort_order=i))
            db.session.commit()

        # 示例套卷
        if Exam.query.count() == 0:
            exams = [
                ('2024年高考物理全国甲卷', 'gaokao', '2024', '全国甲卷', '2024高考真题'),
                ('2024年高考物理新课标I卷', 'gaokao', '2024', '新课标I卷', '2024高考真题'),
                ('2024年高考物理湖北卷', 'gaokao', '2024', '湖北', '2024高考真题'),
                ('2025届湖北省重点高中期中联考', 'mock', '2025', '湖北', '名校模拟卷'),
                ('2025届武汉市高三起点调研', 'mock', '2025', '武汉', '名校模拟卷'),
                ('2024年高考物理广东卷', 'gaokao', '2024', '广东', '2024高考真题'),
            ]
            for name, type_, year, province, desc in exams:
                db.session.add(Exam(name=name, type=type_, year=year,
                                  province=province, description=desc))
            db.session.commit()

        # 导入预置题目数据（首次部署到云端时自动执行）
        if Question.query.count() == 0:
            _import_json_data()


def _import_json_data():
    """从 data/database_export.json 导入预置数据到 PostgreSQL"""
    json_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'database_export.json')
    if not os.path.exists(json_path):
        print("[信息] 未找到预置数据文件，跳过数据导入")
        return

    print("[导入] 正在导入预置数据...")
    import json
    from datetime import datetime

    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # 导入题目（跳过已存在的）
    imported = 0
    for q_data in data.get('questions', []):
        if Question.query.get(q_data['id']):
            continue
        # 移除不需要从 JSON 恢复的关系字段
        q_data.pop('comments', None)
        q_data.pop('favorites', None)
        q_data.pop('images_rel', None)
        # 时间字段
        for tf in ('created_at', 'updated_at'):
            if q_data.get(tf) and isinstance(q_data[tf], str):
                q_data[tf] = datetime.fromisoformat(q_data[tf])
        q = Question(**q_data)
        db.session.add(q)
        imported += 1

    # 导入题图
    for img_data in data.get('question_images', []):
        if QuestionImage.query.get(img_data['id']):
            continue
        for tf in ('created_at',):
            if img_data.get(tf) and isinstance(img_data[tf], str):
                img_data[tf] = datetime.fromisoformat(img_data[tf])
        img = QuestionImage(**img_data)
        db.session.add(img)

    db.session.commit()
    print(f"[OK] 已导入 {imported} 道题目")
    print(f"[OK] 已导入 {len(data.get('question_images', []))} 张题图")


if __name__ == '__main__':
    try:
        init_database()
    except Exception as e:
        print(f"[信息] 数据库已存在，跳过初始化: {e}")
    print("=" * 55)
    print("  高中物理好题分享网站")
    print("  " + "=" * 51)
    print("  启动地址: http://127.0.0.1:5000")
    print("  管理员账号: 狗慕斯 / admin123")
    print("  审核员账号: reviewer / reviewer123")
    print("  " + "=" * 51)
    print("  [提示] 按 Ctrl+C 停止服务器")
    print("=" * 55)
    app.run(debug=True, host='0.0.0.0', port=5000)
