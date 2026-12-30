import os, tempfile
# Tests must not write into the real live feed or settings.
folder = tempfile.mkdtemp()
os.environ["PATCHBAY_DB"] = os.path.join(folder, "test.db")
os.environ["PATCHBAY_STATE"] = os.path.join(folder, "state.json")
