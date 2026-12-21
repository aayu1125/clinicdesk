from .base import *

SECRET_KEY = env("SECRET_KEY")

# Production never runs with debug on, whatever the environment says.
DEBUG = False
