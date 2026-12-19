import ast, glob, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cistic_app.i18n_en import EN
root = os.path.join(os.path.dirname(__file__), "..")
missing = set()
for f in glob.glob(root + "/cistic_app/*.py") + [root + "/cistic.py"]:
    for n in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("_", "tr") and n.args
                and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
            if n.args[0].value not in EN:
                missing.add(n.args[0].value)
assert not missing, missing
print("OK")
