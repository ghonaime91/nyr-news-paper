# 📰 NYR News Paper

![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![Flask](https://img.shields.io/badge/Framework-Flask-red.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)

A dynamic web application for managing and displaying news articles. This project features a backend system to handle news categories, articles, and a user-friendly interface for readers.

---

## 📌 Project Overview
**NYR News Paper** is designed to provide a seamless news reading experience. It allows administrators to organize content by categories and enables users to browse the latest news updates efficiently. The project focuses on clean architecture and simple navigation.

## ✨ Key Features
* **Article Management:** Create, read, update, and delete news articles.
* **Category Organization:** Sort news into specific sections (Politics, Sports, Tech, etc.).
* **Responsive Design:** Optimized for viewing on desktops, tablets, and smartphones.
* **Database Integration:** Structured storage for articles, authors, and timestamps.
* **Search Functionality:** Easily find specific news stories using keywords.

## 🛠 Tech Stack
* **Backend:** Python with **Flask** Framework.
* **Frontend:** HTML5, CSS3, JavaScript (Bootstrap for styling).
* **Database:** SQLite / PostgreSQL (SQLAlchemy ORM).
* **Templating:** Jinja2.

## 🚀 Quick Setup & Execution
You can set up the project on your local machine by running the following commands in your terminal:

```bash
# 1. Clone the repository
git clone [https://github.com/ghonaime91/nyr-news-paper.git](https://github.com/ghonaime91/nyr-news-paper.git)
cd nyr-news-paper

# 2. Create and activate a virtual environment
# Windows:
python -m venv venv && .\venv\Scripts\activate
# Linux/Mac:
# python3 -m venv venv && source venv/bin/activate

# 3. Install required dependencies
pip install -r requirements.txt

# 4. Initialize the database (if applicable)
# python manage.py db upgrade

# 5. Run the application
python app.py
