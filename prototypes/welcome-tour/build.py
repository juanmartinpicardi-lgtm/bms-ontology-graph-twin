"""Make each prototype one file that opens anywhere: inlines src/core.css, src/core.js and the Roobert font.
Edit the files in src/, then run:  python3 prototypes/welcome-tour/build.py"""
import base64, pathlib
here = pathlib.Path(__file__).parent
src = here / "src"
font = base64.b64encode((here / "../../src/projectmodel/app/static/fonts/RoobertVF.woff2").resolve().read_bytes()).decode()
css = (src / "core.css").read_text().replace('url("../../src/projectmodel/app/static/fonts/RoobertVF.woff2")', f'url("data:font/woff2;base64,{font}")')
js = (src / "core.js").read_text()
for name in ("a", "b", "c", "index"):
    html = (src / f"{name}.html").read_text() if (src / f"{name}.html").exists() else (here / f"{name}.html").read_text()
    html = html.replace('<link rel="stylesheet" href="core.css">', f"<style>\n{css}</style>").replace('<script src="core.js"></script>', f"<script>\n{js}</script>")
    (here / f"{name}.html").write_text(html)
    print(name, len(html) // 1024, "KB")
