---
paths:
  - "app/services/*growlio*.py"
  - "app/services/net_worth_service.py"
  - "app/services/account_service.py"
  - "app/services/real_estate_service.py"
  - "app/services/savings_product*.py"
  - "app/services/transaction_service.py"
  - "app/services/transaction_trash_service.py"
  - "app/services/goal_service.py"
  - "app/models/*growlio*.py"
  - "tests/**/*growlio*.py"
---

# growlio 연동

## growlio 연동 (growlio_client.py)

- 예외(`GrowlioNotConfiguredError`/`GrowlioRequestError`/`GrowlioSyncError`)는 `growlio_client.py`에만 정의한다. `app/errors.py` 베이스를 상속해 전역 핸들러가 501/502/409로 매핑하므로 라우터에서 catch하지 않는다.
- 가져오기·동기화 로직은 공용 헬퍼를 재사용한다: `already_linked_growlio_ids(db, model)`(중복 가져오기 방지 — 루프 안에서도 방금 만든 id를 더해 요청 안 중복을 거른다), `commit_growlio_links(db)`(연결을 만든·바꾼 커밋 — 계좌·저축상품·대출의 활성 연결 유니크 인덱스 `uq_*_active_growlio_account_id` 위반을 409로; 동시 가져오기는 사전 검사를 둘 다 통과한다), `to_decimal_krw(raw)`, `find_by_growlio_id(items, id)`. 도메인마다 다른 가져오기 루프 본문은 통합하지 않는다.
- best-effort 보조값(대시보드 미연동 자산 위젯, 목표 상세의 연동 계좌 실적·직접 입금)은 `GrowlioRequestError`와 함께 `growlio_client.MALFORMED_RESPONSE_ERRORS`(키 누락·None·숫자 아님)도 흡수하고, 파싱·계산까지 try 안에서 끝낸다. 응답 모델이 요구하는 칸은 서비스에서 골라 형 변환해 넘긴다 — 원본 dict를 그대로 넘기면 형태가 다를 때 응답 직렬화에서 500이 난다.
- 받아 쓰는 값: 계좌 평가액·원금(`fetch_account_balances` — 투자 상품은 `invested_amount_krw`를 `principal_amount`로, 원금 없는 응답이면 기존 유지), 부동산 시세·대출(`fetch_real_estate_items`), 투자목표 설정(`fetch_investment_goal`, 목표 폼 프리필), 수익률 KPI(`fetch_performance`)·목표 달성 가능성(`fetch_goal_feasibility`) — 뒤 둘은 `goal_service.fetch_growlio_insight`가 묶는다.
  - 목표에 growlio 계좌가 연동돼 있으면 `fetch_account_performance`(그 계좌들만의 XIRR → `eta_with_actual_return_year_month`)와 `fetch_net_deposits`(증권사에서 growlio로 직접 들어온 월 순입금, nestlio push 분 제외, 최근 6개월)도 더한다 — 둘 다 best-effort라 구버전 growlio(404)면 그 필드만 비운다.
  - 복리 ETA(`goal_progress_service.compute_eta_with_return`)는 growlio 없이 nestlio가 계산한다.
- **전체 동기화(`sync_all_*`)**: `account_service.sync_all_accounts`/`savings_product_growlio_service.sync_all_from_growlio`/`real_estate_service.sync_all_from_growlio` 공통 규칙 — growlio 목록은 **1회만** 조회해 매칭하고, 매칭 실패(배우자 소유 등)는 전체를 중단하지 않고 `{id, name, reason}`을 `failed`에 담는다. 반환은 `tuple[int, list[dict]]`. 새 리소스 타입도 이 시그니처를 따른다.
- **입출금 반영 아웃박스(`growlio_push_service`, `GrowlioPushQueue`)**: 저축·투자 거래 저장/수정/삭제의 growlio 반영은 큐 행을 **거래와 같은 커밋으로** 세션에 올리고(`stage` — 따로 커밋하면 그 사이 실패 시 반영이 영영 빠진다) 커밋 뒤 바로 보내 본다(`send_staged`).
  - 실패·토큰 없음이면 남겨 두고, `GET /dashboard/bootstrap`·`GET /net-worth` 응답 후 `flush_pending`이 호출자·공동 소유 행을 재전송한다(잔액 새로고침보다 **먼저** 등록 — BackgroundTasks는 등록 순. 두 작업 등록은 `net_worth_service.schedule_background_refresh` 한 곳에서만 한다).
  - growlio에 `external_ref="nestlio:q{id}"`로 보내 growlio가 중복 기록을 막으므로 재전송이 안전하다.
  - 행은 거래·상품과 FK로 묶지 않는다(삭제돼도 반영할 동작은 남아야 함).
  - 실패는 `_classify`로 가른다 — OFFLINE(접속 실패·401·408·429·미설정: 세지 않고 재전송을 멈춤), 5xx(`server_errors` +1, 그 행만 건너뜀, `MAX_SERVER_ERRORS`에서 포기), 그 밖의 4xx(`attempts` +1, `MAX_ATTEMPTS`에서 포기).
  - 행 하나가 큐 전체를 막지 않게 OFFLINE만 멈춘다.
  - growlio 계좌는 한 사람 것이라 **공동 상품 행의 첫 403/404는 그 사용자만의 거부**(`denied_user_id`, 그 사용자의 재전송에서 빠짐)로 보고, 다른 사용자도 거부해야 `attempts`를 올린다(보낼 다른 활성 사용자가 없으면 첫 거부부터 센다. 배우자를 제거하면 남은 사람이 이미 거부한 공동 행은 포기로 돌려 실패 목록에 띄운다 — `abandon_rows_left_for_removed_user`).
  - 배우자 소유 상품 행은 호출자 토큰으로 보내지 않는다(`send_staged(caller_id=)`).
  - 행은 `FOR UPDATE SKIP LOCKED`로 하나씩 잡아 보낸다(`_claim`) — external_ref를 모르는 구버전 growlio에 같은 행을 동시에 두 번 보내지 않게.
  - push 응답 본문은 쓰지 않으므로 2xx 빈 본문도 성공(`_request(body_required=False)`).
  - 출금 행(`stage(..., "WITHDRAWAL", transaction_id=)`)은 그 거래의 마지막 큐 행이 입금이면 **그 입금을 보낸 계좌**로 간다(그 사이 재연결·연동 해제와 무관) — 큐 기록이 없는 입금(아웃박스 이전 직접 전송분)만 지금 연동된 계좌 기준.
  - growlio가 받은 적 없는 입금은 빼지 않는다: 마지막 입금 행을 포기했으면(미전송) 그 행을 지우고 출금도 만들지 않고(실패 배너에서도 사라짐), 마지막 큐 행이 이미 출금이면(입금을 되돌리고 미연동 상품으로 옮겨 새 입금이 없었다) 그 뒤 상품을 연동했어도 출금하지 않고, 큐 행이 아예 없는데 `OUTBOX_STARTED_AT`(2026-10-09) 이후 만든 거래면 만들 때 미연동이었던 것이라 출금하지 않는다(`stage(transaction_created_at=)`).
  - 아직 재전송 중인 입금은 지우지 않는다(growlio가 받고 응답만 잃었을 수 있다) — 대신 그 뒤의 출금은 앞선 입금이 나갈 때까지 보내지 않고(`_waits_for_deposit` — `send_staged`·`flush_pending` 모두. 입금 대기는 growlio 장애가 아니라 일괄 삭제가 나머지 전송을 멈추지 않는다 — 멈추는 건 OFFLINE뿐, `send_staged_for`의 반환값), 그 입금을 포기하는 순간 기다리던 출금과 쌍으로 지운다(`_drop_withdrawals_of_abandoned`).
  - 제거된 배우자 소유 상품은 큐 행을 만들지 않는다(그 계좌를 아는 토큰이 다시 오지 않는다).
  - 포기한 행은 `last_error`와 함께 `list_failed`에 뜨고 `retry`가 결과를 본 뒤에만 카운터를 바꾼다(`_claim`은 `populate_existing`으로 잠근 뒤 값을 읽는다).
- **기회주의적 갱신(`net_worth_service.refresh_stale_growlio_links`)**: 스케줄러엔 사용자 JWT가 없어 예약 동기화가 불가능하므로, `auto_sync_enabled`이고 `STALE_GROWLIO_LINK_AFTER`(12h)보다 오래된 SavingsProduct/Loan 연동(호출자·공동 소유만)이 있으면 `GET /net-worth`·`GET /dashboard/bootstrap` 응답 후 `BackgroundTasks`로 `sync_all_from_growlio(auto_sync_only=True, owner_user_id=호출자)`를 돌린다 — growlio에 아직 못 보낸 큐 행이 있는 계좌(`growlio_push_service.unsent_account_ids`)는 건너뛴다(growlio 잔액으로 덮으면 그 입금이 nestlio에서 사라진다; 수동 전체 동기화는 그대로 덮는다).
  - 자체 `SessionLocal()`을 열고 절대 raise하지 않는다.
  - **은행 계좌(`sync_all_accounts`)는 돌리지 않는다** — `initial_balance`를 역산 재기준하므로 수동 동기화 전용이다(`models/account.py` 주석).
- **growlio 목표 스냅샷(`growlio_goal_snapshot_service`, `GrowlioGoalSnapshot`)**: 부부 통합 목표가 합산할 각자의 growlio 투자목표(목표금액·부동산 제외 투자자산·월 적립액·입금/배당/수익률)의 마지막 값, 사용자당 한 행.
  - 배우자 JWT가 없어 각자 화면을 열 때 본인 값만 저장한다 — `schedule_background_refresh`의 세 번째 작업 `refresh_if_stale`(통합 목표가 있고 12h 넘었을 때만, 자체 세션, raise 안 함)과 수동 `POST /financial-goals/growlio-snapshot/refresh`(`refresh_own`, 실패는 501/502로 올리고 기존 값 유지).
  - growlio float는 저장 범위로 자르고 NaN은 None.
  - 조회는 `combined_goal_service.active_snapshots`(제거된 사용자 제외).
  - `net_worth_service`가 이 모듈을 부르므로 반대 방향 import 금지(stale 기준 상수도 따로 둔다).
