#!/usr/bin/env python3
"""
추가근무 보고서 생성 스크립트
- approval/chugageunmu.txt: 추가근무 신청 데이터
- approval/commuteList.txt: 출퇴근 기록 데이터
"""

import json
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from calendar import monthrange

# 요일 한글 매핑
WEEKDAY_KR = ['월', '화', '수', '목', '금', '토', '일']

# 기준 출근 시간
STANDARD_WORK_TIME = (9, 30)  # 09:30

# 기본 연장근무 시간 (분)
DEFAULT_OVERTIME_MINUTES = 180  # 3시간


def parse_args():
    parser = argparse.ArgumentParser(description='추가근무 보고서 생성')
    parser.add_argument('--month', type=str, help='대상 월 (예: 2025-12). 미지정시 현재 월')
    return parser.parse_args()


def get_target_month(month_str: str = None) -> tuple:
    """대상 월 파싱. 미지정시 현재 월 반환"""
    if month_str:
        parts = month_str.split('-')
        return int(parts[0]), int(parts[1])
    now = datetime.now()
    return now.year, now.month


def load_json_file(filepath: Path):
    """JSON 파일 로드"""
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)


def filter_by_month(data: list, year: int, month: int, date_field: str = 'nowDate') -> list:
    """특정 월 데이터만 필터링"""
    prefix = f"{year}-{month:02d}"
    return [item for item in data if item.get(date_field, '').startswith(prefix)]


def parse_time(datetime_str: str) -> tuple:
    """datetime 문자열에서 시:분 추출"""
    if not datetime_str:
        return None, None
    # "2025-12-01T09:30:53.76626" 형태
    try:
        time_part = datetime_str.split('T')[1]
        parts = time_part.split(':')
        hour = int(parts[0])
        minute = int(parts[1].split('.')[0])
        return hour, minute
    except:
        return None, None


def calculate_late_minutes(work_time_str: str) -> int:
    """09:30 기준 지각 분 계산"""
    hour, minute = parse_time(work_time_str)
    if hour is None:
        return 0

    work_minutes = hour * 60 + minute
    standard_minutes = STANDARD_WORK_TIME[0] * 60 + STANDARD_WORK_TIME[1]

    if work_minutes > standard_minutes:
        return work_minutes - standard_minutes
    return 0


def format_time_hhmm(datetime_str: str) -> str:
    """datetime 문자열을 HH:MM 형식으로 변환"""
    hour, minute = parse_time(datetime_str)
    if hour is None:
        return "--:--"
    return f"{hour:02d}:{minute:02d}"


def get_week_number(year: int, month: int, day: int) -> int:
    """해당 월 기준 주차 계산 (월요일 시작)"""
    first_day = datetime(year, month, 1)
    target_day = datetime(year, month, day)

    # 첫째 주 월요일 찾기
    first_monday = first_day
    while first_monday.weekday() != 0:  # 0 = 월요일
        first_monday -= timedelta(days=1)

    # 주차 계산
    days_diff = (target_day - first_monday).days
    return (days_diff // 7) + 1


def minutes_to_hhmm(minutes: int) -> str:
    """분을 HH:MM 형식으로 변환"""
    h = minutes // 60
    m = minutes % 60
    return f"{h:02d}:{m:02d}"


def create_template_file(filepath: Path, file_type: str):
    """빈 템플릿 파일 생성"""
    if file_type == 'overtime':
        template = {
            "status": "OK",
            "message": "데이터가 있습니다.",
            "data": []
        }
    else:  # commute
        template = []

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(template, f, ensure_ascii=False, indent=4)


def generate_report(overtime_data: list, commute_data: list, year: int, month: int):
    """보고서 생성"""
    # 출퇴근 데이터를 날짜 기준 딕셔너리로 변환
    commute_dict = {}
    for item in commute_data:
        date = item.get('nowDate')
        if date:
            commute_dict[date] = {
                'work': item.get('correctionWork') or item.get('work'),
                'leave': item.get('correctionLeave') or item.get('leave')
            }

    # 추가근무 데이터 정렬 (날짜순)
    overtime_sorted = sorted(overtime_data, key=lambda x: x.get('nowDate', ''))

    # 결과 저장
    results = []
    week_totals = {}  # 주차별 합계

    for item in overtime_sorted:
        date_str = item.get('nowDate')
        if not date_str:
            continue

        # 날짜 파싱
        date_obj = datetime.strptime(date_str, '%Y-%m-%d')
        day = date_obj.day
        weekday = WEEKDAY_KR[date_obj.weekday()]
        week_num = get_week_number(year, month, day)

        # 출퇴근 데이터 매칭
        commute = commute_dict.get(date_str, {})
        work_time = commute.get('work')
        leave_time = commute.get('leave')

        # 지각 계산
        late_minutes = calculate_late_minutes(work_time)

        # 연장근무 시간 계산 (3시간 - 지각분)
        overtime_minutes = max(0, DEFAULT_OVERTIME_MINUTES - late_minutes)

        results.append({
            'date': date_str,
            'day': day,
            'weekday': weekday,
            'week_num': week_num,
            'work': format_time_hhmm(work_time),
            'leave': format_time_hhmm(leave_time),
            'late_minutes': late_minutes,
            'overtime_minutes': overtime_minutes
        })

        # 주차별 합계
        if week_num not in week_totals:
            week_totals[week_num] = 0
        week_totals[week_num] += overtime_minutes

    # 출력
    print()
    current_week = 0
    total_minutes = 0
    idx = 1

    for r in results:
        # 주차 변경시 합계 출력
        if current_week != 0 and r['week_num'] != current_week:
            print(f"[{current_week}주차 합계: {minutes_to_hhmm(week_totals[current_week]).replace(':', '시간 ')}분]")
            print()

        current_week = r['week_num']

        # 라인 출력
        line = f"{idx:02d}. {year}년 {month:02d}월 {r['day']:02d}일({r['weekday']}) "
        line += f"출근{r['work']} 퇴근{r['leave']} "
        line += f"시간{minutes_to_hhmm(r['overtime_minutes'])}"

        if r['late_minutes'] > 0:
            line += f" ({r['late_minutes']}분 지각)"

        print(line)
        total_minutes += r['overtime_minutes']
        idx += 1

    # 마지막 주차 합계
    if current_week > 0:
        print(f"[{current_week}주차 합계: {minutes_to_hhmm(week_totals[current_week]).replace(':', '시간 ')}분]")

    # 총 합계
    print()
    print(f"[총 합계: {minutes_to_hhmm(total_minutes).replace(':', '시간 ')}분]")
    print()


def main():
    args = parse_args()
    year, month = get_target_month(args.month)

    # 파일 경로
    script_dir = Path(__file__).parent
    overtime_file = script_dir / 'chugageunmu.txt'
    commute_file = script_dir / 'commuteList.txt'

    # 파일 존재 확인 및 템플릿 생성
    missing_files = []

    if not overtime_file.exists():
        missing_files.append(overtime_file)
        create_template_file(overtime_file, 'overtime')

    if not commute_file.exists():
        missing_files.append(commute_file)
        create_template_file(commute_file, 'commute')

    if missing_files:
        print("데이터 파일이 없어서 템플릿을 생성했습니다.")
        print()
        for f in missing_files:
            print(f"  - {f.name}")
        print()
        print("위 파일에 데이터를 채워넣은 후 다시 실행하세요.")
        print()
        print("=== 데이터 형식 안내 ===")
        print()
        print("[chugageunmu.txt] 추가근무 신청 데이터")
        print('  { "status": "OK", "data": [ { "nowDate": "2025-12-01", ... }, ... ] }')
        print()
        print("[commuteList.txt] 출퇴근 기록 데이터")
        print('  [ { "nowDate": "2025-12-01", "work": "2025-12-01T09:30:00", "leave": "2025-12-01T22:00:00" }, ... ]')
        return

    # 데이터 로드
    overtime_raw = load_json_file(overtime_file)
    commute_raw = load_json_file(commute_file)

    # 추가근무 데이터 추출 (status/message/data 구조 처리)
    if isinstance(overtime_raw, dict) and 'data' in overtime_raw:
        overtime_data = overtime_raw['data']
    else:
        overtime_data = overtime_raw

    # 출퇴근 데이터 (배열 형태)
    commute_data = commute_raw

    # 해당 월 필터링
    overtime_filtered = filter_by_month(overtime_data, year, month)
    commute_filtered = filter_by_month(commute_data, year, month)

    if not overtime_filtered:
        print(f"{year}년 {month}월 추가근무 데이터가 없습니다.")
        return

    print(f"=== {year}년 {month:02d}월 추가근무 보고서 ===")
    generate_report(overtime_filtered, commute_filtered, year, month)


if __name__ == '__main__':
    main()
