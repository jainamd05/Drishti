# Try Drishti on your phone

The server runs on your computer, and the phone opens it in Chrome. Your data stays in the SQLite file on the computer (`data/drishti.db`), so the same information appears on every device you open it from.

## 1. Start the server on the computer

If Drishti was already started, open `http://localhost:8000/api/health` first. If it shows `"ok": true` and `"available": true` under `ai`, skip the startup commands and continue to **section 3** for phone voice. Starting a second server on port 8000 produces Windows error 10048.

```powershell
cd backend
python -m pip install -r requirements.txt      # first time only
python -m uvicorn drishti.main:create_app --factory --host 0.0.0.0 --port 8000
```

Keep the server terminal open. Built-in commands work without a model key. For the multi-step Hindi demo below, set `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` in the project-root `.env` before starting. After editing that file, press Ctrl+C **in the server terminal**, rerun the uvicorn command, and reload the phone page. The running process reads its settings at startup.

Open `http://localhost:8000/api/health` on the computer. Under `ai`, look for `available: true` and the provider name. `gemini` or `anthropic` selects cloud understanding. `local` selects built-in commands. A connected provider still needs a working key and internet access to answer.

## 2. Open it over home Wi-Fi (touch only)

1. Connect the phone and computer to the same Wi-Fi.
2. On Windows, run `ipconfig` and note the **IPv4 Address** of the Wi-Fi adapter, for example `192.168.1.24`.
3. In Chrome on the phone, open `http://192.168.1.24:8000`.
4. If Windows asks whether Python may accept connections on a **private** network, allow it. Do not allow public networks.

Everything on screen works this way. **The microphone does not.** Phone browsers only allow it on `https://` addresses.

## 3. Voice on the phone (HTTPS)

Use a temporary HTTPS tunnel to the local server, for example:

```powershell
npx --yes localtunnel --port 8000
```

1. Open the printed `https://...loca.lt` address on the phone and accept the tunnel's notice page. If you set `DRISHTI_ACCESS_TOKEN` in `.env`, open the address with `/?key=YOUR_ACCESS_TOKEN` once.
2. Tap the microphone, allow microphone access, and talk.
3. Stop the tunnel with Ctrl+C when finished.

Use `DRISHTI_ACCESS_TOKEN` to protect the data and actions on a shared tunnel. Keep the link and access token private.

Other options are `cloudflared tunnel --url http://localhost:8000`, or putting the server behind your own HTTPS reverse proxy.

Use **Chrome on Android** for the best speech recognition in Hindi, Marathi and Gujarati. In Chrome's menu, **Add to Home screen** makes it open like an app.

## First voice check (with or without a model key)

Choose your language, finish onboarding, tap the microphone and wait for **Listening**. Try one command at a time. Look for the transcript, listen for the reply, and check the result on screen.

| Language | Create a task | Open the task list |
|---|---|---|
| English | Add a task buy milk | Open tasks |
| हिन्दी | काम जोड़ो दूध लाना | काम खोलो |
| मराठी | काम जोडा दूध आणणे | कामे उघडा |
| ગુજરાતી | કામ ઉમેરો દૂધ લાવવું | કામ ખોલો |

In built-in mode, say “help” for note and reminder examples. If the microphone produces no transcript, verify the HTTPS address and Chrome's microphone permission. If the transcript appears, you can type the same phrase in the voice panel to check the server separately. Built-in understanding runs on your server, but your phone's speech recognizer may still need internet access.

## Multi-step Hindi demo (Gemini or Claude)

1. On first launch, choose **हिन्दी**, give your name, and finish onboarding.
2. Tap the microphone and say, in one go: *"मेरे बेटे राहुल का नंबर 98765 43210 सेव करो, रोज़ सुबह 8 बजे और रात 8 बजे दवाई की याद दिलाना, कल डॉक्टर की अपॉइंटमेंट लगाओ, कल के काम व्यवस्थित करो और होम स्क्रीन पर बड़े बटन कर दो।"* Drishti saves what it can and asks only for what's missing, such as the appointment time.
3. Without ending the conversation, open **संपर्क** (Contacts), tap Rahul, and say *"इसका निकनेम राजू रखो"*. Then say *"दवाई का रिमाइंडर 9 बजे कर दो"*, then *"मराठीत बोल"*.
4. Say *"राहुल को फोन करो"*. A confirmation card appears. Say *"हाँ"* or tap **Confirm**, then tap the big call button.
5. Say *"पहले वाला होम स्क्रीन वापस लाओ"* to restore the earlier layout.
6. Stop the server, start it again, and reload. Everything is still there.

Reminders appear as notifications while Drishti is open or in the background in Chrome. Allow notifications in Settings → Phone notifications. They are not delivered while the browser is completely closed (see the README's limitations).
