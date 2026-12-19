Mira.IDE {{VERSION}}
====================

Mira.IDE is a small editor for Sky pages, the page language of be.imported.
It runs on your own PC. Nothing to install, and no Python needed.

START
  1. Unzip this folder anywhere (your Desktop is fine).
  2. Double-click Mira.IDE.exe. Mira.IDE opens in its own window. It is not a
     web page in your browser; it is a program with its own window (a Deck Host window).
  3. To quit, close that window.

Mira.IDE draws its window with the Microsoft WebView2 runtime. It is built into
Windows 11 and current Windows 10. If your PC does not have it, Mira.IDE tells
you and where to get it (free): https://developer.microsoft.com/microsoft-edge/webview2/

Mira.IDE only talks to this PC (127.0.0.1). It does not open your network.
The first time, Windows may show a blue "Windows protected your PC" box:
choose More info, then Run anyway. (The program is not code-signed yet.)

MAKE A PAGE
  1. Top left, under HOST BINS, click "+ bin". A bin is just a folder on your PC
     that holds your site. Type its path, or click "browse..." and pick or make one.
  2. Right-click the folder in the rail, choose "new file", name it home
     (type .sky). It opens in the editor.
  3. Give it a title in the small headers box on top (for example
     title: Hello), then write the page in the big box below:
         # Hello, world
         This is my first Sky page.
  4. Click KEEP (or Ctrl+S) to save the page to its file. Nothing is written until
     you KEEP.

PREVIEW
  Click "preview" at the bottom. It shows the page the way be.imported will
  paint it, and follows your typing.

PUSH TO be.imported
  1. Make an account at https://be.imported.to and open your account page.
  2. Make a push key there, and copy it.
  3. In Mira.IDE, right-click your folder under HOST BINS and choose
     "link to be.imported...". Paste the key once. Then use the "push" button.
  Your key is kept sealed to your Windows user, outside your site folder, and
  is never shown again.

LEARN SKY
  https://be.imported.to/learn

YOUR SETTINGS
  %LOCALAPPDATA%\mira.ide-app\   (your folder list, linked sites, style sheets)
  Delete that folder to start fresh. Your site folders are not touched.

"delete" in Mira.IDE never erases: it moves the item to a .trash folder
inside your site folder.