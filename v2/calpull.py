"""Run CalPull on the empty test profile, algo trading off, then restore the terminal settings. Same precautions as mt5run.py."""
import shutil,mt5run as m
S=m.M/'MQL5/Scripts/OB2'; S.mkdir(exist_ok=True); bak=m.HERE/'data/config_backup'
if m.running(): raise SystemExit('MetaTrader is running: not touching it.')
shutil.copy(m.HERE/'ea/CalPull.mq5',S); m.wine([str(m.M/'MetaEditor64.exe'),'/compile:C:\\OB2MT5\\MQL5\\Scripts\\OB2\\CalPull.mq5','/log'],60); print('compiled',(S/'CalPull.ex5').exists())
keep=['common.ini','terminal.ini']
for f in keep: shutil.copy2(m.M/'Config'/f,bak/f)
(m.P/'drive_c/ob2_test.ini').write_text('[Charts]\nProfileLast=OB2Test\n[Experts]\nEnabled=0\nAllowLiveTrading=0\n[StartUp]\nScript=OB2\\CalPull\nSymbol=US500\nPeriod=D1\n')
try: m.wine([str(m.M/'terminal64.exe'),'/portable','/profile:OB2Test',r'/config:C:\ob2_test.ini'],100)
finally:
    for f in keep: shutil.copy2(bak/f,m.M/'Config'/f)
p=m.COMMON/'ob2_events.csv'; print(p.exists()); shutil.copy(p,m.HERE/'data/events.csv')
