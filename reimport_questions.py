#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PDF逐题分割导入脚本
====================
从PDF提取文本 → 按题号分割 → 每道题独立入库（含底图）
"""

import re, os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import app, init_database, db
from models import Question, QuestionImage, Category

# ==================== 分割引擎 ====================

def split_questions_from_pages(text_pages):
    """
    从PDF各页文本中智能分割题目
    返回 [(题号, 文本), ...]
    """
    full_text = '\n'.join(text_pages)

    full_text = '\n'.join(text_pages)

    # 尝试多种分割模式，选择分割最细的

    def split_by_pattern(pattern):
        """通用分割：按题号模式分割文本"""
        parts = re.split(pattern, full_text)
        items = []
        # parts结构: [prefix, num1, content1, num2, content2, ...]
        for i in range(1, len(parts) - 1, 2):
            num = parts[i].strip()
            content = parts[i + 1].strip()
            if len(content) > 20:
                items.append((num, content))
        return items

    candidates = []

    # 模式A: "第N题\n" （错题本风格）
    items_a = split_by_pattern(r'(?:^|\n)\s*第(\d+)题\s*\n')
    if len(items_a) >= 2:
        candidates.append(('A', items_a))

    # 模式B: "N．xxx" "N." "N、" 等编号（好题集萃风格）
    items_b = split_by_pattern(r'(?:^|\n)\s*(\d+)[．.、]\s*(?=[^\n])')
    if len(items_b) >= 2:
        candidates.append(('B', items_b))

    # 模式C: 双换行分割 + 包含选项标记
    if len(candidates) < 2:
        blocks = re.split(r'\n\s*\n', full_text)
        items_c = []
        n = 0
        for b in blocks:
            b = b.strip()
            if len(b) > 40 and re.search(r'[A-D]\s*[.、:：）)]', b[:300]):
                n += 1
                items_c.append((str(n), b))
        if len(items_c) >= 2:
            candidates.append(('C', items_c))

    # 一页一题作为保底
    if not candidates:
        items_fallback = [(str(i+1), p.strip()) for i, p in enumerate(text_pages) if len(p.strip()) > 30]
        if items_fallback:
            candidates.append(('F', items_fallback))

    # 选分割最细的（题数最多）
    best = max(candidates, key=lambda x: len(x[1])) if candidates else ('', [])
    return best[1]


def extract_options_from_text(text):
    """从题干中提取选项 A/B/C/D"""
    options = {}
    # 匹配 "A.xxx" "B.xxx" "C.xxx" "D.xxx" 跨行
    pattern = re.compile(
        r'(?:^|\n)\s*'
        r'([A-D])\s*[.、:：）)]\s*'
        r'((?:(?!\n\s*[A-D]\s*[.、:：）)]).)*(?:\n(?!\s*[A-D]\s*[.、:：）)]).*)*)',
        re.MULTILINE
    )
    for m in pattern.finditer(text):
        label, content = m.group(1), m.group(2).strip()
        if content:
            options[label] = content

    # 如果找到至少2个选项才返回
    return options if len(options) >= 2 else {}


def detect_source_type(text):
    """检测来源类型"""
    if '高考' in text or '真题' in text:
        return '高考真题'
    if '模拟' in text or '联考' in text:
        return '名校模考'
    return '经典母题'


def count_stars(diff_text):
    """根据难易词判断难度"""
    hard_words = ['压轴', '难', '困难', '复杂', '综合']
    easy_words = ['基础', '简单', '容易']
    for w in hard_words:
        if w in diff_text:
            return 3
    for w in easy_words:
        if w in diff_text:
            return 1
    return 2


def clean_title(title_text):
    """清理标题，移除多余空格和换行"""
    title_text = re.sub(r'\s+', ' ', title_text).strip()
    if len(title_text) > 60:
        title_text = title_text[:60] + '...'
    return title_text


# ==================== 主导入 ====================

def import_pdf_questions(pdf_dir='static/uploads/pdfs'):
    """导入所有PDF中的题目"""
    pdf_files = sorted([f for f in os.listdir(pdf_dir) if f.endswith('.pdf')
                        and '答案' not in f and '参考' not in f and '解析' not in f])

    # 分类映射
    cat_map = {c.name: c.id for c in Category.query.all()}
    def guess_category(filename, text):
        for cat_name, cid in cat_map.items():
            if cat_name in filename or cat_name in text[:200]:
                return cid
        return 1  # 力学

    total_questions = 0

    for pdf_name in pdf_files:
        pdf_path = os.path.join(pdf_dir, pdf_name)
        base = pdf_name.replace('.pdf', '')

        print(f'\n📄 {pdf_name}...', end=' ', flush=True)

        # 1. 提取文本
        from pdf_parser import extract_text_from_pdf, extract_images_from_pdf
        text_pages = extract_text_from_pdf(pdf_path)

        # 2. 分割题目
        questions = split_questions_from_pages(text_pages)
        if not questions:
            print('未分割出题目，跳过')
            continue

        # 3. 为每页提取题图
        img_dir = os.path.join('static', 'uploads', 'questions')
        os.makedirs(img_dir, exist_ok=True)
        page_images = {}
        try:
            import pypdfium2 as pdfium
            pdf = pdfium.PdfDocument(pdf_path)
            for pi in range(len(pdf)):
                bitmap = pdf[pi].render(scale=1.5)
                pil_img = bitmap.to_pil()
                img_name = f'{base}_p{pi+1}.jpg'
                img_path = os.path.join(img_dir, img_name)
                pil_img.save(img_path, 'JPEG', quality=85)
                page_images[pi] = img_name
            pdf.close()
        except Exception as e:
            print(f'[图提取失败: {e}]', end=' ')

        # 4. 找文本和页码的对应关系
        char_offset = 0
        page_offsets = []
        for pi, ptext in enumerate(text_pages):
            page_offsets.append((char_offset, char_offset + len(ptext), pi))
            char_offset += len(ptext) + 1

        def find_page(text_start, text_end):
            """根据文本偏移找到对应页码"""
            for start, end, pi in page_offsets:
                if start <= text_start < end or start < text_end <= end or (text_start <= start and text_end >= end):
                    return pi
            return 0

        # 5. 构建完整文本用于搜索偏移
        full_text = '\n'.join(text_pages)

        cat_id = guess_category(pdf_name, full_text[:500])
        source_type = detect_source_type(full_text)

        pdf_count = 0
        for num, text in questions:
            # 查找文本在全文中的位置
            text_clean = text[:100].strip()
            pos = full_text.find(text_clean)
            if pos < 0:
                pos = 0
            page_num = find_page(pos, pos + len(text))

            # 提取选项
            options = extract_options_from_text(text)

            # 检测题型：即使用户提取选项失败，也检查文本中是否含有选项标记
            has_option_pattern = bool(re.search(r'[A-D]\s*[.、:：）)]', text[:500]))
            if options or has_option_pattern:
                if '多选' in text[:200]:
                    q_type = '多选'
                else:
                    q_type = '单选'
            elif '实验' in text[:100]:
                q_type = '实验'
            else:
                q_type = '计算'

            # 清理内容 — 移除PDF页码标记和答案页引用
            clean = text
            clean = re.sub(r'—+\s*第\d+页\s*—+', '', clean)
            clean = re.sub(r'答案第\d+页[，, ]*共\d+页', '', clean)
            clean = re.sub(r'\n\s*\n\s*\n', '\n\n', clean)

            # 题目内容（去掉选项部分保留题干）
            content = clean
            if options:
                first_option = len(clean)
                for label in ['A', 'B', 'C', 'D']:
                    m = re.search(rf'{label}\s*[.、:：）)]', clean)
                    if m and m.start() < first_option:
                        first_option = m.start()
                content = clean[:first_option].strip()

            # 标题提取
            title = content[:80].replace('\n', ' ').strip()
            title = re.sub(r'\s+', ' ', title)
            if len(title) > 60:
                title = title[:60] + '...'
            if not title or len(title) < 5:
                title = f'{base} 第{num}题'

            # 创建题目
            q = Question(
                title=title[:200],
                content=content[:5000] if len(content) > 5000 else content,
                category_id=cat_id,
                question_type=q_type,
                difficulty_level=2,
                source_type=source_type,
                source=pdf_name,
                options=json.dumps(options, ensure_ascii=False) if options else '',
                status='approved',
                reviewer_id=1,
            )
            db.session.add(q)
            db.session.flush()

            # 关联题图
            if page_num in page_images:
                qi = QuestionImage(
                    question_id=q.id,
                    filename=page_images[page_num],
                    caption=f'{base} 第{page_num+1}页',
                    sort_order=0
                )
                db.session.add(qi)

            pdf_count += 1
            total_questions += 1

        db.session.commit()
        print(f'✅ {pdf_count}题')

    return total_questions


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # 删除旧题目
        old = Question.query.count()
        QuestionImage.query.delete()
        Question.query.delete()
        db.session.commit()
        print(f'已删除 {old} 道旧题目')

        # 重新导入
        total = import_pdf_questions()
        print(f'\n{"="*50}')
        print(f'共导入 {total} 道独立题目')

        # 统计
        from collections import Counter
        types = Counter(q.question_type for q in Question.query.all())
        print('题型分布:')
        for t, c in types.most_common():
            print(f'  {t}: {c}题')
