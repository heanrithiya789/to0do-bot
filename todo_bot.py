import logging
import sqlite3
import threading # <--- NEW
from datetime import datetime
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler
from flask import Flask # <--- NEW

# --- CONFIGURATION ---
TOKEN = '8399189852:AAF2bFTI8z6traAGA9mKIaNgFfrs6aaX2-4' 

# --- FLASK KEEP-ALIVE (THE HEARTBEAT) ---
app = Flask(__name__)

@app.route('/')
def home():
    return "I am alive!"

def run_http_server():
    # Render assigns a port via the PORT environment variable, default to 8080
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = threading.Thread(target=run_http_server)
    t.start()

# --- DATABASE SETUP (Same as before) ---
def init_db():
    conn = sqlite3.connect('todo.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS tasks
        (id INTEGER PRIMARY KEY AUTOINCREMENT, 
         chat_id INTEGER, 
         task TEXT, 
         due_date TEXT, 
         notified INTEGER DEFAULT 0)
    ''')
    conn.commit()
    conn.close()

# --- BOT COMMANDS (Same as before) ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 Hi! I am your To-Do Bot.\n/add <task> <YYYY-MM-DD HH:MM>\n/list\n/done <id>")

async def add_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        args = context.args
        date_str = f"{args[-2]} {args[-1]}"
        task_name = " ".join(args[:-2])
        datetime.strptime(date_str, '%Y-%m-%d %H:%M')

        conn = sqlite3.connect('todo.db')
        c = conn.cursor()
        c.execute("INSERT INTO tasks (chat_id, task, due_date) VALUES (?, ?, ?)", 
                  (update.effective_chat.id, task_name, date_str))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ Added: '{task_name}' due on {date_str}")
    except (IndexError, ValueError):
        await update.message.reply_text("⚠️ Use format: /add Task Name YYYY-MM-DD HH:MM")

async def list_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = sqlite3.connect('todo.db')
    c = conn.cursor()
    c.execute("SELECT id, task, due_date FROM tasks WHERE chat_id = ? AND notified = 0", (update.effective_chat.id,))
    tasks = c.fetchall()
    conn.close()

    if not tasks:
        await update.message.reply_text("🎉 You have no pending tasks!")
        return

    message = "📅 **Your To-Do List:**\n\n"
    for task in tasks:
        message += f"🆔 {task[0]}: {task[1]} (Due: {task[2]})\n"
    await update.message.reply_text(message)

async def done_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        task_id = int(context.args[0])
        conn = sqlite3.connect('todo.db')
        c = conn.cursor()
        c.execute("DELETE FROM tasks WHERE id = ? AND chat_id = ?", (task_id, update.effective_chat.id))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"🗑️ Task {task_id} removed.")
    except (IndexError, ValueError):
        await update.message.reply_text("⚠️ Usage: /done <task_id>")

# --- BACKGROUND JOB (Same as before) ---
async def check_reminders(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now().strftime('%Y-%m-%d %H:%M')
    conn = sqlite3.connect('todo.db')
    c = conn.cursor()
    c.execute("SELECT id, chat_id, task FROM tasks WHERE due_date <= ? AND notified = 0", (now,))
    due_tasks = c.fetchall()

    for task in due_tasks:
        task_id, chat_id, task_name = task
        try:
            await context.bot.send_message(chat_id=chat_id, text=f"⏰ **REMINDER!**\n{task_name}")
            c.execute("UPDATE tasks SET notified = 1 WHERE id = ?", (task_id,))
            conn.commit()
        except Exception as e:
            print(f"Error: {e}")
    conn.close()

# --- MAIN EXECUTION ---
if __name__ == '__main__':
    init_db()
    
    # 1. Start the Flask Heartbeat
    keep_alive()

    # 2. Start the Bot
    application = ApplicationBuilder().token(TOKEN).build()
    application.add_handler(CommandHandler('start', start))
    application.add_handler(CommandHandler('add', add_task))
    application.add_handler(CommandHandler('list', list_tasks))
    application.add_handler(CommandHandler('done', done_task))
    
    job_queue = application.job_queue
    job_queue.run_repeating(check_reminders, interval=60, first=10)

    print("Bot is running...")
    application.run_polling()