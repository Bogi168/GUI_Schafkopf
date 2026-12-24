# What the app is built with. A change compiles everything again.
PYTHON_VERSION=3.13.11
ANDROID_API=35
OLDEST_ANDROID_API=26
# Python calls Java with `pyjnius`, see system/gui/pictures.py.
REQUIREMENTS="python3==$PYTHON_VERSION,hostpython3==$PYTHON_VERSION,pygame,pyjnius"
