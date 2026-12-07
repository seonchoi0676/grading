from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

import pandas as pd

BASE_DIR = Path("/home/seon/prj/grading")
DATA_DIR = BASE_DIR / "data"
DB_PATH = BASE_DIR / "stat2030.db"
TABLE_NAME = "students"

REQUIRED_COLUMNS = [
    "sid",
    "name",
    "dept",
    "mid",
    "fin",
    "absent",
    "att",
    "hw",
    "total",
    "rank",
    "grade",
]


def find_source_file(data_dir: Path = DATA_DIR) -> Optional[Path]:
    """data/ 디렉토리에서 scr.xls, scr.xlsx, scr.csv 파일을 자동 감지하여 반환한다."""
    for filename in ("scr.xls", "scr.xlsx", "scr.csv"):
        candidate = data_dir / filename
        if candidate.is_file():
            return candidate
    return None


def load_raw_data(file_path: Path) -> pd.DataFrame:
    """확장자 및 인코딩을 자동 감지하여 원본 데이터를 DataFrame으로 로드한다."""
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        for enc in ("utf-8-sig", "cp949", "utf-8", "euc-kr"):
            try:
                return pd.read_csv(file_path, encoding=enc)
            except UnicodeDecodeError:
                continue
        return pd.read_csv(file_path, encoding="cp949", encoding_errors="replace")
    elif suffix == ".xls":
        return pd.read_excel(file_path, engine="xlrd")
    elif suffix == ".xlsx":
        return pd.read_excel(file_path, engine="openpyxl")
    else:
        raise ValueError(f"지원하지 않는 파일 형식입니다: {file_path}")


def calculate_att(absent: float | int) -> int:
    """결석횟수(absent) 기준 출석점수(att, 10점 만점) 산출."""
    if pd.isna(absent):
        return 0
    absent_val = int(absent)
    if absent_val <= 1:
        return 10
    elif absent_val <= 3:
        return 8
    elif absent_val <= 5:
        return 6
    else:
        return 0


def preprocess_and_grade(df: pd.DataFrame) -> pd.DataFrame:
    """
    데이터 전처리 및 성적(att, total, rank, grade) 산출을 수행한다.
    - 원본 순서 보존을 위해 임시 인덱스를 활용
    - name 컬럼 부재 시 학생1, 학생2... 자동 생성
    - dept 컬럼 부재 시 미지정 기본값 처리
    """
    work = df.copy()
    work.columns = [str(col).strip().lower() for col in work.columns]

    n_students = len(work)
    if n_students == 0:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    work["_orig_idx"] = range(n_students)

    if "sid" not in work.columns:
        work["sid"] = [f"{i + 1}" for i in range(n_students)]
    else:
        work["sid"] = work["sid"].astype(str).str.strip()

    if "name" not in work.columns:
        work["name"] = [f"학생{i + 1}" for i in range(n_students)]
    else:
        # 결측치나 빈 문자열인 경우 임시 이름 보완
        names = []
        for idx, val in enumerate(work["name"]):
            if pd.isna(val) or str(val).strip() == "":
                names.append(f"학생{idx + 1}")
            else:
                names.append(str(val).strip())
        work["name"] = names

    if "dept" not in work.columns:
        work["dept"] = "통계학과"
    else:
        work["dept"] = work["dept"].fillna("").astype(str).str.strip()

    for num_col in ("mid", "fin", "absent", "hw"):
        if num_col not in work.columns:
            work[num_col] = 0
        num_series = pd.Series(pd.to_numeric(work[num_col], errors="coerce"), index=work.index)
        work[num_col] = num_series.fillna(0)

    # 1. 출석점수(att) 계산
    work["att"] = work["absent"].apply(calculate_att)

    # 2. 총점(total) 계산: mid + fin + att + hw
    work["total"] = work["mid"] + work["fin"] + work["att"] + work["hw"]

    # 3. 순위(rank) 부여: total 내림차순 -> fin 내림차순 -> 원본 순서(_orig_idx) 오름차순
    work = work.sort_values(
        by=["total", "fin", "_orig_idx"],
        ascending=[False, False, True],
    ).reset_index(drop=True)

    work["rank"] = range(1, n_students + 1)

    # 4. 등급(grade) 부여
    # 비율 상한 기준: A 상위 30% 이내, B 누적 상위 70% 이내, C 누적 상위 95% 이내, F 나머지 및 과락자
    limit_a = int(n_students * 0.30)
    limit_b = int(n_students * 0.70)
    limit_c = int(n_students * 0.95)

    grades: list[str] = []
    att_vals = work["att"].tolist()
    hw_vals = work["hw"].tolist()
    for idx in range(n_students):
        rank_num = idx + 1  # 1-based 순위
        if float(att_vals[idx]) == 0.0 or float(hw_vals[idx]) == 0.0:
            grades.append("F")
        elif rank_num <= limit_a:
            grades.append("A")
        elif rank_num <= limit_b:
            grades.append("B")
        elif rank_num <= limit_c:
            grades.append("C")
        else:
            grades.append("F")

    work["grade"] = grades

    # 원본 순서대로 복원
    work = work.sort_values(by="_orig_idx", ascending=True).reset_index(drop=True)

    return pd.DataFrame(work[REQUIRED_COLUMNS])


def save_to_db(df: pd.DataFrame, db_path: Path = DB_PATH) -> None:
    """계산 완료된 DataFrame을 SQLite stat2030.db의 students 테이블에 저장한다."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        df[REQUIRED_COLUMNS].to_sql(TABLE_NAME, conn, if_exists="replace", index=False)


def is_db_ready(db_path: Path = DB_PATH) -> bool:
    """DB 파일이 존재하고 students 테이블에 1건 이상의 데이터가 있는지 확인한다."""
    if not db_path.is_file():
        return False
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?;",
                (TABLE_NAME,),
            )
            if cursor.fetchone() is None:
                return False
            cursor.execute(f"SELECT COUNT(*) FROM {TABLE_NAME};")
            count = cursor.fetchone()[0]
            return count > 0
    except sqlite3.Error:
        return False


def ensure_database(data_dir: Path = DATA_DIR, db_path: Path = DB_PATH) -> bool:
    """
    stat2030.db가 없거나 비어 있을 때 data/scr.* 파일이 존재하면
    자동으로 전처리하여 DB에 저장한다.
    DB가 준비되었으면 True, 원본 파일도 없고 DB도 없으면 False를 반환한다.
    """
    if is_db_ready(db_path):
        return True

    source_file = find_source_file(data_dir)
    if source_file is None:
        return False

    raw_df = load_raw_data(source_file)
    processed_df = preprocess_and_grade(raw_df)
    save_to_db(processed_df, db_path)
    return is_db_ready(db_path)


def load_all_students(db_path: Path = DB_PATH) -> pd.DataFrame:
    """DB의 students 테이블 전체를 DataFrame으로 조회한다."""
    if not is_db_ready(db_path):
        return pd.DataFrame(columns=REQUIRED_COLUMNS)
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(f"SELECT * FROM {TABLE_NAME}", conn)


def find_student(sid: str, name: str, db_path: Path = DB_PATH) -> Optional[dict]:
    """학번(sid)과 이름(name)이 정확히 일치하는 학생 정보를 dict로 반환한다."""
    if not is_db_ready(db_path):
        return None
    sid_clean = str(sid).strip()
    name_clean = str(name).strip()
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT {', '.join(REQUIRED_COLUMNS)} FROM {TABLE_NAME} "
            "WHERE TRIM(CAST(sid AS TEXT)) = ? AND TRIM(name) = ?;",
            (sid_clean, name_clean),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return dict(zip(REQUIRED_COLUMNS, row))


if __name__ == "__main__":
    src = find_source_file()
    if src is not None:
        raw = load_raw_data(src)
        result = preprocess_and_grade(raw)
        save_to_db(result)
        print(f"전처리 및 DB 저장 완료: {src} -> {DB_PATH} (총 {len(result)}명)")
    else:
        print(f"데이터 파일이 존재하지 않습니다 ({DATA_DIR}/scr.[xls|xlsx|csv]).")
