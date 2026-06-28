#!/usr/bin/env python3
"""C语言题库 Web 平台 - Flask 后端"""
import sqlite3
import json
import random
import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, jsonify, g

app = Flask(__name__)
DB_PATH = os.environ.get("C_QUIZ_DB", os.path.join(os.path.dirname(__file__), "c_question_bank.db"))

# ==================== 数据库工具 ====================

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db:
        db.close()

def query(sql, params=()):
    return get_db().execute(sql, params).fetchall()

def query_one(sql, params=()):
    return get_db().execute(sql, params).fetchone()

def execute(sql, params=()):
    db = get_db()
    cur = db.execute(sql, params)
    db.commit()
    return cur

# ==================== 全局变量（缓存一次请求） ====================

@app.context_processor
def inject_globals():
    nb = query_one("SELECT COUNT(*) FROM notebook")[0]
    total = query_one("SELECT COUNT(*) FROM questions")[0]
    return {"notebook_count": nb, "total_questions": total}

# ==================== 首页 ====================

@app.route("/")
def index():
    stats = {
        "total": query_one("SELECT COUNT(*) FROM questions")[0],
        "choice": query_one("SELECT COUNT(*) FROM questions WHERE question_type='single_choice'")[0],
        "program": query_one("SELECT COUNT(*) FROM questions WHERE question_type='short_answer'")[0],
        "notebook": query_one("SELECT COUNT(*) FROM notebook")[0],
        "exams": query_one("SELECT COUNT(*) FROM exam_records")[0],
        "categories": query("SELECT category, COUNT(*) as cnt FROM questions GROUP BY category ORDER BY cnt DESC"),
        "diff_stats": query("SELECT difficulty, COUNT(*) as cnt FROM questions GROUP BY difficulty"),
    }
    return render_template("index.html", stats=stats)

# ==================== 题库浏览 ====================

def _build_filter_where(category, qtype, difficulty):
    where = ["1=1"]
    params = []
    if category:
        where.append("category = ?"); params.append(category)
    if qtype:
        where.append("question_type = ?"); params.append(qtype)
    if difficulty:
        where.append("difficulty = ?"); params.append(difficulty)
    return " AND ".join(where), params

@app.route("/browse")
def browse():
    category = request.args.get("category", "")
    qtype = request.args.get("type", "")
    difficulty = request.args.get("difficulty", "")
    page = int(request.args.get("page", 1))
    per_page = 20

    categories = query("SELECT category, COUNT(*) as cnt FROM questions GROUP BY category ORDER BY category")

    where_clause, params = _build_filter_where(category, qtype, difficulty)

    total = query_one(f"SELECT COUNT(*) FROM questions WHERE {where_clause}", params)[0]
    total_pages = max(1, (total + per_page - 1) // per_page)

    offset = (page - 1) * per_page
    questions = query(
        f"SELECT * FROM questions WHERE {where_clause} ORDER BY id LIMIT ? OFFSET ?",
        params + [per_page, offset]
    )

    return render_template("browse.html",
        questions=questions, categories=categories,
        current_category=category, current_type=qtype, current_difficulty=difficulty,
        page=page, total_pages=total_pages, total=total)

# ==================== 题目详情 ====================

@app.route("/question/<int:qid>")
def question_detail(qid):
    q = query_one("SELECT * FROM questions WHERE id = ?", (qid,))
    if not q:
        return "题目不存在", 404

    options = query("SELECT * FROM options WHERE question_id = ? ORDER BY id", (qid,))
    in_notebook = query_one("SELECT COUNT(*) FROM notebook WHERE question_id = ?", (qid,))[0] > 0

    ref = request.args.get("ref", "browse")
    category = request.args.get("category", "")
    qtype = request.args.get("type", "")
    difficulty = request.args.get("difficulty", "")

    where_clause, params = _build_filter_where(category, qtype, difficulty)

    # 错题本来源 → 限定在错题本范围内跳转
    if ref == "notebook":
        notebook_ids = [r[0] for r in query("SELECT question_id FROM notebook ORDER BY question_id")]
        if notebook_ids:
            idx = notebook_ids.index(qid) if qid in notebook_ids else -1
            prev_q = notebook_ids[idx - 1] if idx > 0 else None
            next_q = notebook_ids[idx + 1] if idx >= 0 and idx < len(notebook_ids) - 1 else None
            first_id = notebook_ids[0]
            last_id = notebook_ids[-1]
            filter_count = len(notebook_ids)
            filter_pos = idx + 1 if idx >= 0 else 0
        else:
            prev_q = next_q = first_id = last_id = None
            filter_count = filter_pos = 0
    else:
        prev_q = query_one(f"SELECT MAX(id) FROM questions WHERE {where_clause} AND id < ?", params + [qid])[0]
        next_q = query_one(f"SELECT MIN(id) FROM questions WHERE {where_clause} AND id > ?", params + [qid])[0]
        first_id = query_one(f"SELECT MIN(id) FROM questions WHERE {where_clause}", params)[0]
        last_id = query_one(f"SELECT MAX(id) FROM questions WHERE {where_clause}", params)[0]
        filter_count = query_one(f"SELECT COUNT(*) FROM questions WHERE {where_clause}", params)[0]
        filter_pos = query_one(f"SELECT COUNT(*) FROM questions WHERE {where_clause} AND id <= ?", params + [qid])[0] if filter_count else 0

    exam_id = request.args.get("exam_id", 0, type=int)

    return render_template("question.html", q=q, options=options,
                           in_notebook=in_notebook, prev_id=prev_q, next_id=next_q,
                           first_id=first_id, last_id=last_id,
                           filter_count=filter_count, filter_pos=filter_pos,
                           ref=ref, exam_id=exam_id,
                           filter_category=category, filter_type=qtype, filter_difficulty=difficulty)

# ==================== 模拟考试 ====================

@app.route("/exam")
def exam_index():
    history = query("SELECT * FROM exam_records ORDER BY created_at DESC LIMIT 10")
    return render_template("exam_index.html", history=history)

@app.route("/exam/generate", methods=["POST"])
def exam_generate():
    all_choice = query("SELECT id FROM questions WHERE question_type='single_choice'")
    choice_pool = [r[0] for r in all_choice]
    if len(choice_pool) < 30:
        return "题库选择题不足30道", 400

    selected_choice = random.sample(choice_pool, min(30, len(choice_pool)))

    # 编程题：从有代码的题中随机选4道
    prog_pool = [r[0] for r in query(
        "SELECT id FROM questions WHERE question_type='short_answer' AND code_snippet IS NOT NULL AND code_snippet != ''"
    )]
    selected_program = random.sample(prog_pool, min(4, len(prog_pool)))

    # 不够4道则从全部编程题补
    if len(selected_program) < 4:
        existing = set(selected_program)
        remaining = [r[0] for r in query("SELECT id FROM questions WHERE question_type='short_answer'") if r[0] not in existing]
        need = 4 - len(selected_program)
        selected_program.extend(random.sample(remaining, min(need, len(remaining))))

    details = json.dumps({
        "choice_ids": selected_choice,
        "program_ids": selected_program,
        "answers": {},
        "scores": {}
    }, ensure_ascii=False)

    cur = execute(
        "INSERT INTO exam_records (title, details) VALUES (?, ?)",
        (f"模拟考试 {datetime.now().strftime('%m-%d %H:%M')}", details)
    )
    return redirect(url_for("exam_take", exam_id=cur.lastrowid))

@app.route("/exam/<int:exam_id>")
def exam_take(exam_id):
    exam = query_one("SELECT * FROM exam_records WHERE id = ?", (exam_id,))
    if not exam:
        return "考试记录不存在", 404

    details = json.loads(exam["details"])
    choice_ids = details["choice_ids"]
    program_ids = details["program_ids"]

    choice_questions = []
    for cid in choice_ids:
        q = query_one("SELECT * FROM questions WHERE id = ?", (cid,))
        if q:
            opts = query("SELECT * FROM options WHERE question_id = ? ORDER BY id", (cid,))
            choice_questions.append({"q": q, "options": opts})

    program_questions = [query_one("SELECT * FROM questions WHERE id = ?", (pid,)) for pid in program_ids if query_one("SELECT * FROM questions WHERE id = ?", (pid,))]

    return render_template("exam.html",
        exam=exam, choice_questions=choice_questions,
        program_questions=program_questions)

@app.route("/exam/<int:exam_id>/submit", methods=["POST"])
def exam_submit(exam_id):
    exam = query_one("SELECT * FROM exam_records WHERE id = ?", (exam_id,))
    if not exam:
        return "考试记录不存在", 404

    details = json.loads(exam["details"])
    choice_ids = details["choice_ids"]
    program_ids = details["program_ids"]

    # 批改选择题
    choice_score = 0
    choice_results = []
    for cid in choice_ids:
        q = query_one("SELECT * FROM questions WHERE id = ?", (cid,))
        user_ans = request.form.get(f"choice_{cid}", "").strip().upper()
        correct_ans = (q["answer"] or "").strip().upper()
        is_correct = (user_ans == correct_ans)
        if is_correct:
            choice_score += 2
        choice_results.append({
            "id": cid, "title": q["title"],
            "user_answer": user_ans, "correct_answer": correct_ans,
            "is_correct": is_correct, "explanation": q["explanation"] or ""
        })

    # 编程题自评（在考试页有隐藏的默认0字段，现在根据用户调整的分数计算）
    program_score = 0
    program_results = []
    for pid in program_ids:
        q = query_one("SELECT * FROM questions WHERE id = ?", (pid,))
        user_code = request.form.get(f"program_{pid}", "").strip()
        self_func = int(request.form.get(f"self_func_{pid}", 0))
        self_style = int(request.form.get(f"self_style_{pid}", 0))
        self_io = int(request.form.get(f"self_io_{pid}", 0))
        total = self_func + self_style + self_io
        program_score += total
        program_results.append({
            "id": pid, "title": q["title"],
            "user_code": user_code,
            "reference_code": q["code_snippet"] or q["answer"] or "",
            "self_func": self_func, "self_style": self_style, "self_io": self_io, "total": total
        })

    total_score = choice_score + program_score

    details["answers"] = {f"choice_{cid}": request.form.get(f"choice_{cid}", "") for cid in choice_ids}
    details["answers"].update({f"program_{pid}": request.form.get(f"program_{pid}", "") for pid in program_ids})
    details["scores"] = {
        "choice_score": choice_score, "program_score": program_score, "total_score": total_score,
        "choice_results": choice_results, "program_results": program_results
    }

    execute(
        "UPDATE exam_records SET total_score=?, choice_score=?, program_score=?, details=? WHERE id=?",
        (total_score, choice_score, program_score, json.dumps(details, ensure_ascii=False), exam_id)
    )
    return redirect(url_for("exam_result", exam_id=exam_id))

@app.route("/exam/<int:exam_id>/result")
def exam_result(exam_id):
    exam = query_one("SELECT * FROM exam_records WHERE id = ?", (exam_id,))
    if not exam:
        return "考试记录不存在", 404

    details = json.loads(exam["details"])
    scores = details.get("scores", {})

    return render_template("exam_result.html",
        exam=exam, scores=scores,
        choice_results=scores.get("choice_results", []),
        program_results=scores.get("program_results", []))

@app.route("/exam/<int:exam_id>/update_score", methods=["POST"])
def exam_update_score(exam_id):
    """AJAX: 更新编程题自评分"""
    exam = query_one("SELECT * FROM exam_records WHERE id = ?", (exam_id,))
    if not exam:
        return jsonify({"status": "error", "msg": "考试不存在"}), 404

    details = json.loads(exam["details"])
    scores = details.get("scores", {})
    program_results = scores.get("program_results", [])

    new_program = 0
    for pr in program_results:
        pid = str(pr["id"])
        pr["self_func"] = int(request.form.get(f"self_func_{pid}", pr.get("self_func", 0)))
        pr["self_style"] = int(request.form.get(f"self_style_{pid}", pr.get("self_style", 0)))
        pr["self_io"] = int(request.form.get(f"self_io_{pid}", pr.get("self_io", 0)))
        pr["total"] = pr["self_func"] + pr["self_style"] + pr["self_io"]
        new_program += pr["total"]

    new_total = scores["choice_score"] + new_program
    scores["program_score"] = new_program
    scores["total_score"] = new_total
    scores["program_results"] = program_results
    details["scores"] = scores

    execute(
        "UPDATE exam_records SET total_score=?, program_score=?, details=? WHERE id=?",
        (new_total, new_program, json.dumps(details, ensure_ascii=False), exam_id)
    )
    return jsonify({"status": "ok", "total_score": new_total, "program_score": new_program})

# ==================== 错题本 ====================

@app.route("/notebook")
def notebook():
    category = request.args.get("category", "")
    cats = get_db().execute("""
        SELECT q.category, COUNT(*) as cnt
        FROM notebook n JOIN questions q ON n.question_id = q.id
        GROUP BY q.category ORDER BY cnt DESC
    """).fetchall()

    if category:
        rows = get_db().execute("""
            SELECT n.id as nb_id, n.created_at as nb_created, n.user_note,
                   q.id, q.title, q.category, q.question_type, q.difficulty
            FROM notebook n JOIN questions q ON n.question_id = q.id
            WHERE q.category = ? ORDER BY nb_created DESC
        """, (category,)).fetchall()
    else:
        rows = get_db().execute("""
            SELECT n.id as nb_id, n.created_at as nb_created, n.user_note,
                   q.id, q.title, q.category, q.question_type, q.difficulty
            FROM notebook n JOIN questions q ON n.question_id = q.id
            ORDER BY nb_created DESC
        """).fetchall()

    items = [dict(r) for r in rows]
    return render_template("notebook.html", items=items, categories=cats, current_category=category)

@app.route("/notebook/add", methods=["POST"])
def notebook_add():
    qid = request.form.get("question_id")
    if query_one("SELECT COUNT(*) FROM notebook WHERE question_id = ?", (qid,))[0]:
        return jsonify({"status": "ok", "msg": "已在错题本中"})
    execute("INSERT INTO notebook (question_id) VALUES (?)", (qid,))
    return jsonify({"status": "ok", "msg": "已加入错题本"})

@app.route("/notebook/remove", methods=["POST"])
def notebook_remove():
    execute("DELETE FROM notebook WHERE id = ?", (request.form.get("notebook_id"),))
    return jsonify({"status": "ok", "msg": "已移除"})

@app.route("/notebook/batch_add", methods=["POST"])
def notebook_batch_add():
    ids_str = request.form.get("ids", "")
    if not ids_str:
        return jsonify({"status": "error", "msg": "没有选择题目"})
    ids = [int(x) for x in ids_str.split(",") if x.strip()]
    added = 0
    for qid in ids:
        if not query_one("SELECT COUNT(*) FROM notebook WHERE question_id = ?", (qid,))[0]:
            execute("INSERT INTO notebook (question_id) VALUES (?)", (qid,))
            added += 1
    return jsonify({"status": "ok", "msg": f"已添加 {added} 道错题"})

# ==================== 启动 ====================

if __name__ == "__main__":
    print("📚 C语言题库 Web 平台启动中...")
    print(f"   数据库: {DB_PATH}")
    print("   浏览器打开: http://localhost:8080")
    app.run(debug=True, host="0.0.0.0", port=8080)
