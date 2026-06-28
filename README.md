# 📘 C语言在线题库

C语言学习题库 Web 平台，支持题库浏览、模拟考试、自动批改、错题本管理。

## 功能

- **题库浏览** — 按分类/类型/难度筛选 544 道题目，支持上下题快捷切换
- **模拟考试** — 随机生成 30 道选择题 + 4 道编程题，含进度提示
- **自动批改** — 选择题自动判分，编程题对照答案自评
- **错题本** — 一键收藏错题，支持分类筛选和跳转

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动服务
python app.py

# 3. 浏览器打开
# http://localhost:8080
```

数据库文件 `c_question_bank.db` 已包含在仓库中，开箱即用。也可通过环境变量指定自定义数据库：

```bash
C_QUIZ_DB=/path/to/your.db python app.py
```

## 系统要求

- Python 3.7+
- Flask 3.0+

## 项目结构

```
├── app.py              # Flask 主程序
├── c_question_bank.db  # SQLite 题库（544题）
├── templates/          # Jinja2 页面模板
│   ├── base.html           # 公共布局
│   ├── index.html          # 首页
│   ├── browse.html         # 题库浏览
│   ├── question.html       # 题目详情
│   ├── exam.html           # 考试作答
│   ├── exam_index.html     # 考试入口
│   ├── exam_result.html    # 考试结果
│   └── notebook.html       # 错题本
├── static/
│   └── style.css       # 样式
└── requirements.txt
```

## 数据库表结构

| 表名 | 说明 |
|------|------|
| questions | 题目主表（标题、题干、类型、难度、分类、答案、解析、代码） |
| options | 选择题选项表 |
| notebook | 错题本 |
| exam_records | 考试记录 |
| practice_records | 练习记录 |
