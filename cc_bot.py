#!/usr/bin/env python3
# cc_bot.py - Telegram Bot + CC Cleaner (With Removed File Export)

import re
import os
import time
import logging
from datetime import datetime
from pathlib import Path

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ========== CONFIGURATION ==========
BOT_TOKEN = "8783400020:AAEWclLcq1aqk_GZQEAXF5IYQdhjcmnffAg"  # @BotFather ကနေ ရယူပါ
ALLOWED_USERS = [6909588986, 7621227664, 1710800022]  # သုံးခွင့်ပြုထားတဲ့ Telegram User ID များ

# ========== CC CLEANER LOGIC ==========

def luhn_check(card_num):
    """Luhn Algorithm - ကတ်နံပါတ်မှန်မမှန်"""
    card_num = card_num.replace(" ", "").replace("-", "")
    if not card_num.isdigit():
        return False
    total = 0
    reverse_digits = card_num[::-1]
    for i, digit in enumerate(reverse_digits):
        n = int(digit)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0

def is_expired(mm, yy):
    """သက်တမ်းကုန်သွားရင် True ပြန်မယ်"""
    try:
        mm = int(mm)
        yy = int(yy)
        if yy < 100:
            yy += 2000
        now = datetime.now()
        if yy < now.year:
            return True
        if yy == now.year and mm < now.month:
            return True
        return False
    except:
        return True

def extract_cc(line):
    """စာကြောင်းထဲက CC ကို ဆွဲထုတ်မယ်"""
    # Pattern 1: PAN|MM|YY|CVV
    match = re.search(r'(\d{13,19})\s*[|:;,\t]+\s*(\d{1,2})\s*[|:;,\t]+\s*(\d{2,4})\s*[|:;,\t]+\s*(\d{3,4})', line)
    if match:
        return match.groups()
    
    # Pattern 2: PAN|MM|YYYY|CVV
    match = re.search(r'(\d{13,19})\s*[|:;,\t]+\s*(\d{1,2})\s*[|:;,\t]+\s*(\d{4})\s*[|:;,\t]+\s*(\d{3,4})', line)
    if match:
        pan, mm, yy, cvv = match.groups()
        yy = yy[-2:]
        return (pan, mm, yy, cvv)
    
    # Pattern 3: Log Format (TYPE|CARD|EXP|CVV|FILE)
    parts = line.strip().split('|')
    if len(parts) >= 5:
        card = re.sub(r'\D', '', parts[1].strip())
        exp = parts[2].strip()
        cvv_raw = parts[3].strip()
        cvv = re.sub(r'\D', '', cvv_raw)
        
        if card and cvv:
            exp_match = re.search(r'(\d{1,2})[-/](\d{2,4})', exp)
            if exp_match:
                mm = exp_match.group(1)
                yy = exp_match.group(2)
                if len(yy) == 4:
                    yy = yy[-2:]
                return (card, mm, yy, cvv)
    
    return None

def process_cc_file(input_path: str, output_path: str, removed_path: str, check_luhn: bool = True, check_expiry: bool = True) -> dict:
    """
    CC Cleaner ကို Run ပြီး ရလာဒ်ပြန်ပေးမယ်
    - output_path: သန့်ရှင်းတဲ့ ကတ်တွေ (Valid)
    - removed_path: ဖယ်လိုက်ရတဲ့ ကတ်တွေ (Invalid, Expired, etc.)
    """
    valid_cards = set()
    removed_cards = set()  # ဒီမှာ ဖယ်လိုက်တဲ့ဟာတွေကို သိမ်းမယ်
    total = 0
    expired_count = 0
    invalid_count = 0
    trash_count = 0
    removed_count = 0  # စုစုပေါင်းဖယ်လိုက်တဲ့အရေအတွက်
    
    with open(input_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            total += 1
            result = extract_cc(line)
            
            # ကတ်ပုံစံမကျရင် အမှိုက်ထဲထည့် (ဒါပေမယ့် ဖယ်လိုက်တဲ့စာရင်းမှာ မထည့်တော့ဘူး)
            if not result:
                trash_count += 1
                continue
            
            pan, mm, yy, cvv = result
            is_rejected = False
            reject_reason = ""
            
            # Luhn စစ်
            if check_luhn and not luhn_check(pan):
                invalid_count += 1
                is_rejected = True
                reject_reason = "Luhn_Fail"
            
            # Expired စစ် (Luhn ကျမှပဲ စစ်မယ်)
            if not is_rejected and check_expiry and is_expired(mm, yy):
                expired_count += 1
                is_rejected = True
                reject_reason = "Expired"
            
            # CVV အရှည်စစ်
            if not is_rejected and (len(cvv) < 3 or len(cvv) > 4):
                invalid_count += 1
                is_rejected = True
                reject_reason = "Invalid_CVV"
            
            # ပုံသေပုံစံထုတ်
            formatted = f"{pan}|{mm}|{yy}|{cvv}"
            
            if is_rejected:
                # ဖယ်လိုက်တဲ့ဟာကို removed_cards ထဲထည့်
                removed_cards.add(formatted)
                removed_count += 1
                continue
            
            # အကုန်ပြည့်မှသာ valid ထဲထည့်
            valid_cards.add(formatted)
    
    # Clean File (Valid) ရေးမယ်
    with open(output_path, 'w', encoding='utf-8') as f:
        for card in sorted(valid_cards):
            f.write(card + '\n')
    
    # Removed File (Rejected) ရေးမယ်
    with open(removed_path, 'w', encoding='utf-8') as f:
        for card in sorted(removed_cards):
            f.write(card + '\n')
    
    return {
        'total': total,
        'valid': len(valid_cards),
        'expired': expired_count,
        'invalid': invalid_count,
        'trash': trash_count,
        'removed_count': removed_count  # စုစုပေါင်းဖယ်လိုက်တဲ့အရေအတွက်
    }

# ========== TELEGRAM BOT HANDLERS ==========

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/start command"""
    user_id = update.effective_user.id
    if user_id not in ALLOWED_USERS:
        await update.message.reply_text("⛔ ခွင့်မပြုပါ။")
        return
    
    await update.message.reply_text(
        "👋 မင်္ဂလာပါ။ CC Cleaner Bot ကို ကြိုဆိုပါတယ်။\n\n"
        "📤 `.txt` file တစ်ခုကို ပို့ပေးလိုက်ပါ။\n"
        "Bot က ကြော်ငြာတွေ၊ Expired ကတ်တွေကို ဖယ်ရှားပြီး\n"
        "Clean လုပ်ထားတဲ့ file ကို ပြန်ပို့ပေးမှာပါ။\n\n"
        "📁 **File 2 ခု ပြန်ရမယ်:**\n"
        "1. `cleaned_xxx.txt` - သန့်ရှင်းတဲ့ကတ်တွေ\n"
        "2. `removed_xxx.txt` - ဖယ်လိုက်ရတဲ့ကတ်တွေ\n\n"
        "⚙️ /settings - Luhn/Expiry ဖွင့်/ပိတ်ရန်"
    )

async def settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/settings command"""
    user_id = update.effective_user.id
    if user_id not in ALLOWED_USERS:
        await update.message.reply_text("⛔ ခွင့်မပြုပါ။")
        return
    
    if 'check_luhn' not in context.user_data:
        context.user_data['check_luhn'] = True
    if 'check_expiry' not in context.user_data:
        context.user_data['check_expiry'] = True
    
    luhn_status = "✅ ON" if context.user_data['check_luhn'] else "❌ OFF"
    expiry_status = "✅ ON" if context.user_data['check_expiry'] else "❌ OFF"
    
    await update.message.reply_text(
        f"⚙️ **Settings**\n\n"
        f"Luhn Check : {luhn_status}\n"
        f"Expiry Check : {expiry_status}\n\n"
        f"ပြောင်းချင်ရင်:\n"
        f"/luhn_on - Luhn ဖွင့်မယ်\n"
        f"/luhn_off - Luhn ပိတ်မယ်\n"
        f"/expiry_on - Expiry ဖွင့်မယ်\n"
        f"/expiry_off - Expiry ပိတ်မယ်",
        parse_mode='Markdown'
    )

async def toggle_luhn(update: Update, context: ContextTypes.DEFAULT_TYPE, status: bool):
    user_id = update.effective_user.id
    if user_id not in ALLOWED_USERS:
        await update.message.reply_text("⛔ ခွင့်မပြုပါ။")
        return
    context.user_data['check_luhn'] = status
    await update.message.reply_text(f"✅ Luhn Check {'ON' if status else 'OFF'} ပြီးပါပြီ။")

async def toggle_expiry(update: Update, context: ContextTypes.DEFAULT_TYPE, status: bool):
    user_id = update.effective_user.id
    if user_id not in ALLOWED_USERS:
        await update.message.reply_text("⛔ ခွင့်မပြုပါ။")
        return
    context.user_data['check_expiry'] = status
    await update.message.reply_text(f"✅ Expiry Check {'ON' if status else 'OFF'} ပြီးပါပြီ။")

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Document (file) လက်ခံတဲ့ Handler"""
    user_id = update.effective_user.id
    if user_id not in ALLOWED_USERS:
        await update.message.reply_text("⛔ ခွင့်မပြုပါ။")
        return

    document = update.message.document
    file_name = document.file_name or "unknown.txt"

    if not file_name.endswith('.txt'):
        await update.message.reply_text("⚠️ `.txt` file ကိုပဲ ပို့ပေးပါ။")
        return

    if document.file_size > 50 * 1024 * 1024:
        await update.message.reply_text("⚠️ File size က 50MB ထက်ကြီးတယ်။")
        return

    check_luhn = context.user_data.get('check_luhn', True)
    check_expiry = context.user_data.get('check_expiry', True)

    status_msg = await update.message.reply_text(
        f"⏳ Processing `{file_name}`...\n"
        f"Luhn: {'✅' if check_luhn else '❌'} | Expiry: {'✅' if check_expiry else '❌'}",
        parse_mode='Markdown'
    )

    try:
        # ၁။ File ကို Download ဆွဲမယ်
        file = await context.bot.get_file(document.file_id)
        input_path = f"temp_input_{user_id}_{int(time.time())}.txt"
        await file.download_to_drive(input_path)

        # ၂။ Cleaner ကို Run မယ် (output ၂ ခုရမယ်)
        output_path = f"temp_output_{user_id}_{int(time.time())}.txt"
        removed_path = f"temp_removed_{user_id}_{int(time.time())}.txt"
        result = process_cc_file(input_path, output_path, removed_path, check_luhn, check_expiry)

        # ၃။ Clean လုပ်ပြီးသား file ကို ပြန်ပို့မယ် (File 1)
        if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            with open(output_path, 'rb') as f:
                await update.message.reply_document(
                    document=f,
                    filename=f"cleaned_{file_name}",
                    caption=(
                        f"✅ **Clean File**\n"
                        f"📊 စုစုပေါင်း: {result['total']:,} ကြောင်း\n"
                        f"✅ ကျန်ခဲ့တယ်: {result['valid']:,} ကြောင်း"
                    ),
                    parse_mode='Markdown'
                )
        else:
            await update.message.reply_text("⚠️ Clean လုပ်ပြီးတဲ့ file က ဗလာဖြစ်နေတယ်။")

        # ၄။ ဖယ်လိုက်တဲ့ ကတ်တွေကို ပြန်ပို့မယ် (File 2)
        if os.path.exists(removed_path) and os.path.getsize(removed_path) > 0:
            with open(removed_path, 'rb') as f:
                await update.message.reply_document(
                    document=f,
                    filename=f"removed_{file_name}",
                    caption=(
                        f"🗑️ **Removed Cards**\n"
                        f"⏰ Expired: {result['expired']:,} ကြောင်း\n"
                        f"❌ Invalid/Luhn Fail: {result['invalid']:,} ကြောင်း\n"
                        f"🗑️ စုစုပေါင်းဖယ်လိုက်ရတယ်: {result['removed_count']:,} ကြောင်း"
                    ),
                    parse_mode='Markdown'
                )
        else:
            await update.message.reply_text("✅ ဖယ်လိုက်ရတဲ့ ကတ်တွေ မရှိပါဘူး။")

        # ၅။ စာရင်းအင်းအကျဉ်းချုပ် ထပ်ပို့မယ်
        await update.message.reply_text(
            f"📊 **Summary**\n"
            f"📥 Total Input: {result['total']:,}\n"
            f"✅ Valid Cards: {result['valid']:,}\n"
            f"🗑️ Removed Cards: {result['removed_count']:,}\n"
            f"📄 Junk/Trash Lines: {result['trash']:,}",
            parse_mode='Markdown'
        )

    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}")
    finally:
        # ၆။ Temp file တွေကို ရှင်းမယ်
        for path in [input_path, output_path, removed_path]:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except:
                    pass
        
        try:
            await status_msg.delete()
        except:
            pass

# ========== MAIN ==========

def main():
    logging.basicConfig(
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        level=logging.INFO
    )
    
    app = Application.builder().token(BOT_TOKEN).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("settings", settings))
    app.add_handler(CommandHandler("luhn_on", lambda u, c: toggle_luhn(u, c, True)))
    app.add_handler(CommandHandler("luhn_off", lambda u, c: toggle_luhn(u, c, False)))
    app.add_handler(CommandHandler("expiry_on", lambda u, c: toggle_expiry(u, c, True)))
    app.add_handler(CommandHandler("expiry_off", lambda u, c: toggle_expiry(u, c, False)))
    
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    
    print("=" * 50)
    print("🤖 CC Cleaner Bot is running... (With Removed File Export)")
    print("=" * 50)
    
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()