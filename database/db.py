from contextlib import contextmanager
import os

from dotenv import load_dotenv
import mysql.connector

from services.duplicate_detector import generate_content_hash

load_dotenv()

TABLE_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(150) NOT NULL,
        email VARCHAR(190) NOT NULL,
        target_role VARCHAR(150),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_users_email (email)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS resumes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        filename VARCHAR(255) NOT NULL,
        extracted_text LONGTEXT,
        skills LONGTEXT,
        education LONGTEXT,
        experience LONGTEXT,
        content_hash VARCHAR(64),
        applicable_categories TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS jobs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        title VARCHAR(255) NOT NULL,
        company VARCHAR(255),
        location VARCHAR(255),
        salary VARCHAR(255),
        experience_required VARCHAR(255),
        min_experience_years INT NULL,
        max_experience_years INT NULL,
        education_required LONGTEXT,
        required_skills LONGTEXT,
        preferred_skills LONGTEXT,
        raw_text LONGTEXT,
        source VARCHAR(50) DEFAULT 'text',
        content_hash VARCHAR(64),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_jobs_content_hash (content_hash)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS job_skills (
        id INT AUTO_INCREMENT PRIMARY KEY,
        job_id INT NOT NULL,
        skill_name VARCHAR(100) NOT NULL,
        requirement_type VARCHAR(20) NOT NULL,
        INDEX idx_job_skills_job_id (job_id),
        INDEX idx_job_skills_name (skill_name),
        CONSTRAINT fk_job_skills_job
            FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS resume_job_matches (
        id INT AUTO_INCREMENT PRIMARY KEY,
        resume_id INT NOT NULL,
        job_id INT NOT NULL,
        final_score DOUBLE NOT NULL,
        skill_score DOUBLE NOT NULL,
        semantic_score DOUBLE NOT NULL,
        tfidf_score DOUBLE NOT NULL,
        embedding_score DOUBLE NOT NULL,
        semantic_method VARCHAR(50) NOT NULL,
        experience_score DOUBLE NOT NULL,
        education_score DOUBLE NOT NULL,
        matched_skills LONGTEXT,
        missing_skills LONGTEXT,
        weights_used LONGTEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_resume_job_match (resume_id, job_id),
        CONSTRAINT fk_match_resume FOREIGN KEY (resume_id) REFERENCES resumes(id) ON DELETE CASCADE,
        CONSTRAINT fk_match_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS saved_jobs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        resume_id INT NOT NULL,
        job_id INT NOT NULL,
        notes VARCHAR(255) NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_saved_resume_job (resume_id, job_id),
        CONSTRAINT fk_saved_resume FOREIGN KEY (resume_id) REFERENCES resumes(id) ON DELETE CASCADE,
        CONSTRAINT fk_saved_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS applications (
        id INT AUTO_INCREMENT PRIMARY KEY,
        resume_id INT NULL,
        job_id INT NULL,
        company VARCHAR(255) NOT NULL,
        job_title VARCHAR(255) NOT NULL,
        status VARCHAR(50) NOT NULL DEFAULT 'applied',
        applied_date DATE NOT NULL,
        interview_date DATETIME NULL,
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_app_resume FOREIGN KEY (resume_id) REFERENCES resumes(id) ON DELETE SET NULL,
        CONSTRAINT fk_app_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE SET NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS interview_questions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        resume_id INT NULL,
        job_id INT NULL,
        question_type VARCHAR(30) NOT NULL,
        question TEXT NOT NULL,
        sample_answer TEXT,
        candidate_answer TEXT,
        feedback TEXT,
        score INT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_iq_resume FOREIGN KEY (resume_id) REFERENCES resumes(id) ON DELETE SET NULL,
        CONSTRAINT fk_iq_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE SET NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
]


def get_connection():
    """Create and return a MySQL database connection using environment variables."""
    host = os.getenv("DB_HOST", "127.0.0.1")
    # Avoid ~2s Windows IPv6 (::1) fallback delay when connecting to local MySQL
    if host.strip().lower() == "localhost":
        host = "127.0.0.1"
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    database = os.getenv("DB_NAME")
    port = int(os.getenv("DB_PORT", "3306"))

    if not user or password is None or not database:
        raise ValueError(
            "Database configuration missing. Set DB_HOST, DB_USER, DB_PASSWORD, and DB_NAME in .env."
        )

    return mysql.connector.connect(
        host=host,
        user=user,
        password=password,
        database=database,
        port=port,
        charset="utf8mb4",
    )


@contextmanager
def db_cursor(dictionary: bool = False, commit: bool = False):
    """Yield a MySQL cursor and handle commit/rollback and closing cleanly."""
    connection = get_connection()
    cursor = connection.cursor(dictionary=dictionary)
    try:
        yield connection, cursor
        if commit:
            connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def _ensure_resume_hash_column(cursor):
    """Add content_hash column/index to resumes if upgrading from an older schema."""
    cursor.execute("SHOW COLUMNS FROM resumes LIKE 'content_hash'")
    if cursor.fetchone() is None:
        cursor.execute(
            "ALTER TABLE resumes ADD COLUMN content_hash VARCHAR(64) NULL AFTER experience"
        )

    cursor.execute(
        "SELECT id, extracted_text FROM resumes WHERE content_hash IS NULL AND extracted_text IS NOT NULL"
    )
    for resume_id, extracted_text in cursor.fetchall():
        cursor.execute(
            "UPDATE resumes SET content_hash = %s WHERE id = %s",
            (generate_content_hash(extracted_text), resume_id),
        )

    cursor.execute("SHOW INDEX FROM resumes WHERE Column_name = 'content_hash'")
    if cursor.fetchone() is None:
        cursor.execute(
            """
            SELECT content_hash FROM resumes
            WHERE content_hash IS NOT NULL
            GROUP BY content_hash HAVING COUNT(*) > 1
            """
        )
        index_sql = (
            "CREATE INDEX idx_resumes_content_hash ON resumes (content_hash)"
            if cursor.fetchone() is not None
            else "CREATE UNIQUE INDEX uq_resumes_content_hash ON resumes (content_hash)"
        )
        cursor.execute(index_sql)


def ensure_all_tables():
    """Initialize all database tables and 30-day cleanup event using a single connection."""
    connection = get_connection()
    cursor = connection.cursor()

    try:
        for ddl in TABLE_STATEMENTS:
            cursor.execute(ddl)
        _ensure_resume_hash_column(cursor)
        connection.commit()

        # Best-effort MySQL event (startup cleanup also removes expired jobs reliably)
        try:
            cursor.execute(
                """
                CREATE EVENT IF NOT EXISTS ev_cleanup_old_fetched_jobs
                ON SCHEDULE EVERY 1 DAY
                DO
                    DELETE FROM jobs
                    WHERE source IN ('apify_linkedin', 'apify_naukri')
                      AND created_at < DATE_SUB(NOW(), INTERVAL 30 DAY)
                """
            )
            connection.commit()
        except Exception:
            pass
    finally:
        cursor.close()
        connection.close()
