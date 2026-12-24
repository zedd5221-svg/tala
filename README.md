# Tala

A desktop AI assistant for Windows, with a pixel-art office where every AI you connect is its own little robot.

![The office: Gemini and Ollama work at their desks, Groq and Mistral rest on the sofa, OpenRouter walks around](docs/office.png)

*The office on a pretend work day. The numbers are made up.*

## What she does

- **Ask.** Say "Hey Tala" or press `Ctrl+Shift+Space`, then ask. She takes one screenshot, asks one of your AIs, says the answer out loud and shows the same words.
- **Guide.** Press `Ctrl+Shift+G`, pick one window and say what you are working on. She watches that window and speaks up only when she has a useful tip.
- **Office.** See all your AIs at once. They work at their desks, rest on the sofa when they hit a limit, and walk around when they are free. When one hits its limit, the next one takes the job.

She only sees and speaks. She never clicks, types or runs anything on your computer.

She understands English and Taglish. The music and sounds are chiptunes, made by the app itself.

## Install

You need Windows and Python 3.12 or newer. It was tested on Windows 11 with Python 3.14. A microphone is optional: you can also type.

```powershell
git clone https://github.com/zedd5221-svg/tala.git
cd tala
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

On the first start, **Settings** opens on the **Start-up** page. Press **Download** there to get the speech files (393 MB, once). Without them, everything except listening works.

## Connect an AI

Open **Settings**, pick an AI, paste your API key, choose a model and press **Test it**.

| AI | Good to know |
| --- | --- |
| Gemini | Free tier |
| Groq | Free, small daily limit |
| OpenRouter | Free models end in `:free` |
| Mistral | Check its current free plan |
| DeepSeek | Paid, needs credit |
| Ollama | Runs on your PC, no key |
| Custom | Any service with an OpenAI-style address |

Plans change, so check the service's own website. Use one account per service.

## Make it a normal app

```powershell
.venv\Scripts\python build.py D:\Tala
```

This makes `D:\Tala\Tala.exe`. It takes several minutes and needs about 1.5 GB. The app can also start with Windows: tick that on the **Start-up** page. Run the same command again after a change. Your settings stay.

## Privacy

- **Listening** happens on your computer. Your question goes to an AI only as text.
- **Screenshots** are taken only when you ask, or while Guide is on. They stay in memory and are deleted after the answer. She shows you the first one before it is sent.
- **Blocked windows:** no screenshot while a window title contains words like *bank*, *password* or *GCash*. The list is in `config.py`.
- **API keys** are kept in Windows Credential Manager, never in a file.
- **Free AI plans** may use what you send to improve their products, so send nothing private.

## Good to know

- She sometimes wakes up when nobody called her, for example at "Hay, talaga?". Press **Cancel**, or lower the sensitivity under **Settings > Microphone**.
- Closing the office does not stop her. To quit, right-click the star next to the clock.
- To change her name, wake phrase or blocked words, edit `config.py`.

## Made with

[PySide6](https://doc.qt.io/qtforpython-6/), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) with Whisper, [RapidOCR](https://github.com/RapidAI/RapidOCR) and [pyttsx3](https://github.com/nateshmbhat/pyttsx3).
