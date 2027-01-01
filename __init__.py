from flask import Flask
from flask_login import LoginManager
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from dotenv import load_dotenv
import os


# Load environment variables from .env file
load_dotenv()


# Setup of key Flask object (app)
app = Flask(__name__)

# Configure Flask Port, default to 8587 which is same as Docker setup
app.config['FLASK_PORT'] = int(os.environ.get('FLASK_PORT') or 8587)

# Configure Code Runner port, default 8591
app.config['RUNNER_PORT'] = int(os.environ.get('RUNNER_PORT') or 8591)

# Configure Flask to handle JSON with UTF-8 encoding versus default ASCII
app.config['JSON_AS_ASCII'] = False  # Allow emojis, non-ASCII characters in JSON responses


# Initialize Flask-Login object
login_manager = LoginManager()
login_manager.init_app(app)

# Allowed servers for cross-origin resource sharing (CORS)
# Static allowed origins for local development
allowed_origins = [
    'http://localhost:4500',
    'http://127.0.0.1:4500',
    'http://localhost:4599',
    'http://127.0.0.1:4599',
    'http://localhost:4600',
    'http://127.0.0.1:4600',
    'http://localhost:4000',
    'http://127.0.0.1:4000',
    'https://open-coding-society.github.io',
    # Regex pattern to match any subdomain of opencodingsociety.com. flask-cors only checks that the
    # origin STARTS with a match, so without the $ "https://x.opencodingsociety.com.evil.example" is
    # allowed too, and with credentials on that would let any site read a logged-in user's responses.
    r'https://([a-z0-9-]+\.)+opencodingsociety\.com$',
    'https://opencodingsociety.com',
]

cors = CORS(
   app,
   supports_credentials=True,
   origins=allowed_origins,
   methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"]
)


# The starting accounts are named after their roles, in the words of this server's kit (KIT, in
# model/dataconfigs/README.md): teacher, or manager or owner. The settings below win over that.
from model import account_types  # here and not at the top: it reads KIT, which may come from .env
_admin, _staff, _member = (account_types.name_of(definition) for definition in ('admin', 'staff', 'member'))
# Admin Defaults
app.config['ADMIN_USER'] = os.environ.get('ADMIN_USER') or f'{_admin} Name'
app.config['ADMIN_UID'] = os.environ.get('ADMIN_UID') or _admin.lower()
app.config['ADMIN_PASSWORD'] = os.environ.get('ADMIN_PASSWORD') or os.environ.get('DEFAULT_PASSWORD') or '123Qwerty!'
app.config['ADMIN_PFP'] = os.environ.get('ADMIN_PFP') or 'default.png'
# Teacher Defaults
app.config['TEACHER_USER'] = os.environ.get('TEACHER_USER') or f'{_staff} Name'
app.config['TEACHER_UID'] = os.environ.get('TEACHER_UID') or _staff.lower()
app.config['TEACHER_PASSWORD'] = os.environ.get('TEACHER_PASSWORD') or os.environ.get('DEFAULT_PASSWORD') or '123Qwerty!'
app.config['TEACHER_PFP'] = os.environ.get('TEACHER_PFP') or 'default.png'
# Mentor Defaults. A kit that has the role starts with Ada Lovelace (Business calls her an Advisor), unless MENTOR_USER or
# MENTOR_UID names somebody else; any other server has one only when MENTOR_UID is set. There is no password for it here:
# without one in the environment the account is not made
_mentor = account_types.shown_name('Mentor')
_kit_has_mentor = account_types.is_kit() and account_types.in_kit('Mentor')
if _kit_has_mentor and not (os.environ.get('MENTOR_USER') or os.environ.get('MENTOR_UID')):
    _mentor_name, _mentor_uid, _mentor_pfp = 'Ada Lovelace', 'ada', 'ada.png'
else:
    _mentor_name, _mentor_uid, _mentor_pfp = f'{_mentor} Name', _mentor.lower() if _kit_has_mentor else '', 'default.png'
app.config['MENTOR_USER'] = os.environ.get('MENTOR_USER') or _mentor_name
app.config['MENTOR_UID'] = os.environ.get('MENTOR_UID') or _mentor_uid
app.config['MENTOR_PASSWORD'] = os.environ.get('MENTOR_PASSWORD') or os.environ.get('DEFAULT_PASSWORD')
app.config['MENTOR_PFP'] = os.environ.get('MENTOR_PFP') or _mentor_pfp
if app.config['MENTOR_UID'] and not app.config['MENTOR_PASSWORD']:
    print(f"No starting {_mentor} account: set MENTOR_PASSWORD or DEFAULT_PASSWORD to have one.")
    app.config['MENTOR_UID'] = ''
# Default User Defaults
app.config['USER_NAME'] = os.environ.get('USER_NAME') or f'{_member} Name'
app.config['USER_UID'] = os.environ.get('USER_UID') or _member.lower()
app.config['USER_PASSWORD'] = os.environ.get('USER_PASSWORD') or os.environ.get('DEFAULT_PASSWORD') or '123Qwerty!'
app.config['USER_PFP'] = os.environ.get('USER_PFP') or 'default.png'
# Defaults
app.config['DEFAULT_PASSWORD'] = os.environ.get('DEFAULT_PASSWORD') or '123Qwerty!'  # must follow the password rule in model/user.py
app.config['DEFAULT_PFP'] = os.environ.get('DEFAULT_PFP') or 'default.png'
# Signing secret for password-reset tokens issued by Spring's ResetCode.java.
# Must match RESET_TOKEN_SECRET in the spring repo's .env -- Flask verifies these
# tokens locally (no call back to Spring). No default -- unset means the
# frontend-driven reset-password endpoint is closed.
app.config['RESET_TOKEN_SECRET'] = os.environ.get('RESET_TOKEN_SECRET')
# OAuth client ID a student's Google ID token must be issued for. No default: unset means
# no signup is auto-activated.
app.config['GOOGLE_CLIENT_ID'] = os.environ.get('GOOGLE_CLIENT_ID')
# Convenience user. A kit has one only when MY_UID is set
app.config['MY_NAME'] = os.environ.get('MY_NAME') or 'convenience'
app.config['MY_UID'] = os.environ.get('MY_UID') or ('' if account_types.is_kit() else 'convenience')
app.config['MY_PASSWORD'] = os.environ.get('MY_PASSWORD') or os.environ.get('DEFAULT_PASSWORD') or '123Qwerty!'
app.config['MY_PFP'] = os.environ.get('MY_PFP') or 'default.png'
app.config['MY_ROLE'] = os.environ.get('MY_ROLE') or 'User'


# Browser settings
SECRET_KEY = os.environ.get('SECRET_KEY') or 'SECRET_KEY' # secret key for session management
SESSION_COOKIE_NAME = os.environ.get('SESSION_COOKIE_NAME') or 'sess_python_flask'
JWT_TOKEN_NAME = os.environ.get('JWT_TOKEN_NAME') or 'jwt_python_flask'
JWT_TOKEN_MAX_AGE = int(os.environ.get('JWT_TOKEN_MAX_AGE') or 604800)  # Default: 1 week (604800 seconds)
app.config['SECRET_KEY'] = SECRET_KEY
app.config['SESSION_COOKIE_NAME'] = SESSION_COOKIE_NAME
app.config['JWT_TOKEN_NAME'] = JWT_TOKEN_NAME
app.config['JWT_TOKEN_MAX_AGE'] = JWT_TOKEN_MAX_AGE


# Database settings
IS_PRODUCTION = os.environ.get('IS_PRODUCTION') or None
dbName = 'user_management'
DB_ENDPOINT = os.environ.get('DB_ENDPOINT') or None
DB_USERNAME = os.environ.get('DB_USERNAME') or None
DB_PASSWORD = os.environ.get('DB_PASSWORD') or None
if DB_ENDPOINT and DB_USERNAME and DB_PASSWORD:
   # Production - Use MySQL
   DB_PORT = '3306'
   DB_NAME = dbName
   dbString = f'mysql+pymysql://{DB_USERNAME}:{DB_PASSWORD}@{DB_ENDPOINT}:{DB_PORT}'
   dbURI =  dbString + '/' + dbName
   backupURI = None  # MySQL backup would require a different approach
else:
   # Development - Use SQLite
   dbString = 'sqlite:///volumes/'
   dbURI = dbString + dbName + '.db'
   backupURI = dbString + dbName + '_bak.db'
# A server that signs logins with the key written in this file lets anyone who reads the source sign one for any
# account, so a production server (IS_PRODUCTION=true, or a MySQL database) refuses to start without its own key.
_runs_in_production = os.environ.get('IS_PRODUCTION', 'false').lower() == 'true' or bool(DB_ENDPOINT and DB_USERNAME and DB_PASSWORD)
if _runs_in_production and SECRET_KEY == 'SECRET_KEY':
    raise RuntimeError("SECRET_KEY is not set (or is the placeholder from the source). Set a long random "
                       "SECRET_KEY in the server's environment before starting in production.")
if _runs_in_production and not os.environ.get('DEFAULT_PASSWORD'):
    print("WARNING: DEFAULT_PASSWORD is not set, so seeded and reset accounts use the password written in the source.")
# Set database configuration in Flask app
app.config['DB_ENDPOINT'] = DB_ENDPOINT
app.config['DB_USERNAME'] = DB_USERNAME
app.config['DB_PASSWORD'] = DB_PASSWORD
app.config['SQLALCHEMY_DATABASE_NAME'] = dbName
app.config['SQLALCHEMY_DATABASE_STRING'] = dbString
app.config['SQLALCHEMY_DATABASE_URI'] = dbURI
app.config['SQLALCHEMY_BACKUP_URI'] = backupURI
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
migrate = Migrate(app, db)


# Image upload settings
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # maximum size of uploaded content
app.config['UPLOAD_EXTENSIONS'] = ['.jpg', '.png', '.gif']  # supported file types
app.config['UPLOAD_FOLDER'] = os.path.join(app.instance_path, 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Data folder for shared file-based storage
app.config['DATA_FOLDER'] = os.path.join(app.instance_path, 'data')
os.makedirs(app.config['DATA_FOLDER'], exist_ok=True)


# GITHUB settings
app.config['GITHUB_API_URL'] = 'https://api.github.com'
app.config['GITHUB_TOKEN'] = os.environ.get('GITHUB_TOKEN') or None
app.config['GITHUB_TARGET_TYPE'] = os.environ.get('GITHUB_TARGET_TYPE') or 'user'
app.config['GITHUB_TARGET_NAME'] = os.environ.get('GITHUB_TARGET_NAME') or 'open-coding-society'
# The organization whose repositories, forks included, count toward a user's commits in analytics
app.config['GITHUB_ORG'] = os.environ.get('GITHUB_ORG') or 'Open-Coding-Society'


# Gemini API settingsa
app.config['GEMINI_SERVER'] = os.environ.get('GEMINI_SERVER') or 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent'
app.config['GEMINI_API_KEY'] = os.environ.get('GEMINI_API_KEY') or None


# GROQ API settings
app.config['GROQ_SERVER'] = os.environ.get('GROQ_SERVER') or 'https://api.groq.com/openai/v1/chat/completions'
app.config['GROQ_API_KEY'] = os.environ.get('GROQ_API_KEY') or None