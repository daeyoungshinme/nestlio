---
paths:
  - "app/services/transaction_*.py"
  - "app/services/card_service.py"
  - "app/services/recurring_service.py"
  - "app/services/expense_project_service.py"
  - "app/routers/transactions.py"
  - "app/routers/cards.py"
  - "app/models/*transaction*.py"
  - "app/models/card.py"
  - "app/schemas/transaction.py"
  - "tests/**/*transaction*.py"
  - "tests/**/*csv*.py"
---

# 거래 — CSV·결제카드·환불·되돌리기·출처

저축 분류·기록자 vs 쓴 사람은 [app/services/CLAUDE.md](../../app/services/CLAUDE.md)에 있다(모든 집계에 걸리는 규칙).

- **CSV 가져오기·내보내기**: `transaction_import_service`(흐름) + `transaction_import_parsing`(`parsing` — 칸 해석·이름 매칭, 순수 함수) + `transaction_import_inference`(`inference` — 메모 이력·가맹점 키워드 카테고리 추론, 거래 폼 제안과 공유). **칸별 해석 규칙과 처리 단계의 정본은 `import_rows` docstring**과 각 `parsing`·`inference` 함수의 docstring이다 — 규칙을 바꾸면 거기를 고치고 여기에 옮겨 적지 않는다. 고칠 때 지킬 것:
  - 진입점은 `import_rows`다. `import_csv`는 CSV 문자열을 행으로 나눠 위임만 하므로 매칭·건너뛰기 로직은 `import_rows` 쪽만 고친다.
  - 칸을 추가하거나 이름을 바꾸면 `CSV_HEADER`(라벨이면 `CSV_TYPE_LABELS`/`CSV_TYPE_BY_LABEL`)·`export_csv`·헤더 없는 파일용 `parsing.POSITIONAL_COLUMNS`·헤더 별칭 `parsing.COLUMN_ALIASES`를 함께 바꾼다. 결제수단 값·라벨의 정본은 `app/constants/payment_methods.py`.
  - 재업로드는 멱등이어야 한다: 이미 있는 거래는 **비어 있는** 칸만 채우고(`_backfill`) 기존 값·카테고리는 덮어쓰지 않는다. 채울 때도 환불 규칙을 지킨다 — 원 거래를 채우면 연결된 환불이 따라가고, 연결된 환불 행은 채우지 않는다. **카드·계좌·결제수단·소유자·묶음 항목·태그는 병합 기준에 넣지 않는다** — 넣으면 칸을 채워 다시 올릴 때 묶음이 갈라져 중복 생성된다(`_ImportGroup`). 태그는 병합한 줄들의 합집합이고, 재업로드는 태그가 하나도 없는 거래에만 붙인다(연결된 환불도 `follow_original_tags`로 따라감).
  - 카드가 있어도 계좌 칸에 적힌 계좌가 우선이다 — 화면 입력(카드 우선)과 반대인 것은 의도다(`_parse_line` 주석).
  - 조회는 `_ImportContext`·`_existing_by_day`에서 한 번에 한다. 행마다 DB·학습 메모·이름 목록을 훑지 않는다.
- **결제카드(`Card`)**: 거래에 카드가 있으면 `account_id`·`payment_method`는 저장 시 카드의 결제계좌·종류로 **복사**한다(조회 때 카드에서 꺼내지 않음 — 잔액·순자산·목표 집계는 `account_id`만 본다).
  - 신용카드도 결제일이 아니라 사용일에 결제계좌에서 빠진다.
  - 수정 때 카드가 그대로면 저장된 계좌를 유지한다(결제계좌를 바꿔도 지난 거래는 실제로 나간 계좌에 남고, 비활성 카드의 거래도 고칠 수 있게).
  - 새로 지정하는 카드만 활성이어야 한다(`CardNotFoundError` 400).
  - 계좌·저축상품도 같다 — 새로 지정할 때만 활성 검사(`validate_references(new_account=, new_product=)`, 비활성 항목은 잔액·순자산에서 빠진다).
  - 반복거래도 계좌·카드·쓴 사람·결제수단·태그를 갖고(`RecurringExpense`, 태그는 연결 표 `recurring_expense_tags`) 자동 생성 거래에 넘긴다(태그는 그 회차의 반복거래 태그 이름으로 — 반복거래 태그를 바꿔도 이미 만든 거래는 그대로) — 저장 규칙은 거래와 같다(새로 지정할 때만 활성 검사, 카드면 결제계좌·종류 복사, 카드가 그대로면 저장값 유지). 생성 때 카드가 살아 있으면 카드의 **지금** 결제계좌로, 그 사이 비활성이 된 상품·카드·계좌와 제거된 쓴 사람은 비우고 만든다(매일 실패하지 않게 — `recurring_service._payment_for_generation`).
  - 목표 자금원도 같다 — 새로 연결할 때만 활성 검사(`goal_service._apply_funding_sources`)하고, 비활성 자금원은 연동 행을 남긴 채 목표 금액·계획액에서 빠진다(`goal_progress_service.active_funding_sources`).
  - 계좌 종류 `card`는 2026-10 `cards` 테이블로 옮겨 없어졌다(마이그레이션 `b7e3c9a1d4f6`).
- **환불**(`transaction_refund_service`): 금액이 **음수인 지출 거래** + `refund_of_id`(원 거래, `ON DELETE SET NULL`).
  - 환불 여부는 연결이 아니라 부호로 판단한다(`is_refund` — CSV로 들어왔거나 원 거래를 지운 환불은 연결이 없다).
  - 합계(`SUM(amount)`)는 손대지 않아도 돌아온 날의 달에서 빠진다.
  - 화면·CSV는 양수로 주고받고 서버가 부호를 붙인다(CSV 구분 라벨 `CSV_REFUND_LABEL`).
  - 저축 아닌 지출에만, 원 거래를 잠근 뒤 환불 합 ≤ 원 금액(생성·수정·복원 모두, 초과 409).
  - 원 거래의 카테고리·쓴 사람·계좌·카드·결제수단·묶음 항목(`FOLLOWED_FIELDS`)을 바꾸면 같은 값이던 환불도 따라간다(`follow_original` — 거래 수정과 지출 묶음 일괄 묶기 `assign_transactions` 공용). 거꾸로 연결된 환불은 그 칸을 원 거래와 다른 새 값으로 바꿀 수 없다(`ensure_follows_original` 409, 지금 값을 그대로 보내는 것은 허용). 연결이 없는 환불은 자유롭게 고친다.
  - 태그도 따라가는 칸이다 — 연결 표라 `FOLLOWED_FIELDS`가 아니라 `follow_original_tags`·`ensure_tags_follow_original`가 같은 규칙(같은 태그 집합이던 환불만 따라감, 다른 새 태그로 바꾸면 409)을 따로 맡는다. 환불을 만들 때 원 거래 태그를 복사한다.
  - 날짜는 원 거래 날짜와 같거나 뒤(`ensure_not_before_original` 400 — 생성과 연결된 환불의 날짜 수정). 거꾸로 원 거래 날짜는 가장 이른 환불 날짜까지만 뒤로 옮길 수 있다(`ensure_not_after_refunds` 400).
  - 원 거래를 지우면 FK가 환불의 연결을 비운다. 스냅샷에 환불 id(`refund_ids`)를 남겨, 원 거래를 되살리면 아직 연결이 비어 있고 날짜가 원 거래보다 앞서지 않는 환불을 작은 금액부터 원 금액 안에서 다시 잇고(넘치거나 그 사이 날짜를 앞당긴 것은 경고 — `transaction_trash_service._relink_refunds`) 되살리며 비운 칸(비활성 계좌·카드 등)도 따라 비운다. 둘 다 휴지통에 있으면 상대 스냅샷을 고쳐 두어(`_patch_deleted_snapshot` — 잠근 뒤 읽는다) 어느 순서로 되살려도 다시 이어진다. 되살리기 전에 관련 스냅샷(자기·원 거래·환불)을 id 순으로 한꺼번에 잠근다(`_lock_snapshots` — 원 거래와 환불을 동시에 되살릴 때 교착 방지).
  - 지운 환불을 되살릴 때 원 거래가 그 사이 더 이상 환불을 받을 수 없게 됐으면(수입·저축으로 바뀜 — `accepts_refunds`, 날짜가 환불 뒤로 감) 연결 없이 되살리고 경고한다(원 거래를 되살릴 때와 같은 기준). 다시 이으면 따라가는 칸은 원 거래의 지금 값으로 맞춘다(환불 생성처럼 활성 여부는 다시 보지 않는다).
  - 가져오기 되돌리기(`bulk_delete_transactions(keep_snapshots=False)`)는 지울 거래에 연결된 환불도 함께 지우되 환불은 스냅샷을 남긴다(`refunds_deleted`) — 남기면 원 거래 없이 지출만 줄고, 같은 파일을 다시 올리면 같은 지출을 또 환불할 수 있다.
  - **지출을 건수·평균·최댓값·비중으로 세는 코드를 새로 쓰면 음수 행을 어떻게 할지 정한다**(자주 쓰는 항목·메모 추론·소액 반복·정기결제는 제외, 예산 알림은 건너뜀, 하루 요약은 따로 표시).
- **지운 거래 되돌리기**(`transaction_trash_service`): 단건 삭제(`transaction_service._stage_delete`)는 삭제와 같은 커밋으로 `DeletedTransaction`(id = 거래 id, 컬럼 값 JSON 스냅샷 — `Transaction` 테이블 칸 전체를 순회하므로 새 칸도 자동 포함)을 남긴다(`stage_snapshot`). 연결 표(태그)는 칸이 아니라 자동으로 담기지 않는다 — 태그는 이름 `tag_names`로 남겨 되살릴 때 다시 붙이고(그 사이 지운 태그는 다시 만든다), 다시 잇는 환불은 원 거래의 지금 태그를 받는다. 새 연결 표를 만들면 스냅샷에 따로 넣는다.
  - 복원 잠금은 id만 고른다(`deleted_by`가 `lazy="joined"`라 엔티티째 FOR UPDATE면 Postgres가 거부 — 잠금 일반 규칙은 tests/CLAUDE.md의 FOR UPDATE 가드).
  - 일괄 삭제는 CSV 가져오기 되돌리기 전용이라 라우터가 `keep_snapshots=False`로 부른다(같은 파일을 다시 올리면 돌아오고, 남기면 수백 건이 목록을 덮는다).
  - `restore_deleted`는 같은 id로 다시 만들고 저축상품 잔액·growlio 입금 큐를 생성과 같은 커밋으로 다시 반영한다 — 없어졌거나 비활성인 계좌·저축상품·카드는 비우고 경고(`warnings`), 카테고리가 그 사이 저축이 아니게 됐으면 상품 연결만 비우고 경고(생성 때 `validate_savings_link`와 같은 규칙), 카테고리가 없거나 구분이 어긋나면 `TransactionNotRestorableError` 409.
  - 되살린 지출의 예산·용돈 알림은 라우터가 생성과 같이 `alert_budget_after_transaction_save`로.
  - 보관은 `DELETED_RETENTION_DAYS`(30일 — 복원 잠금도 이 기간 안의 스냅샷만 고른다, 정리 잡이 실패해 남은 행 포함), 정리는 `daily-due-date-check`의 `purge_deleted`(실패해도 반복거래 생성은 계속, 잡은 실패).
  - 커밋 뒤 growlio 전송은 `growlio_push_service.send_staged_for`(거래 생성·수정·삭제와 공용).
  - `transaction_service` → `transaction_trash_service` 단방향.
- **대출 상환 연결**(`loan_repayment_service`): 거래·반복거래의 `loan_id`를 고르면 그달 이자(잔액 × 이율 ÷ 12 추정, 같은 달에 이미 낸 이자는 뺌)를 뺀 원금만큼 대출 잔액을 줄이고 `Transaction.loan_principal`에 남긴다 — 수정·삭제는 이 값으로 되돌리고, 휴지통 복원은 다시 계산하지 않고 이 값을 뺀다.
  - 저축 아닌 지출에만, 활성·직접 등록·이자율 있는 대출만 새로 연결한다(`is_linkable` — 프론트 `utils/loanLink.ts`와 같은 기준). growlio 담보대출은 동기화가 잔액을 덮어써서 안 된다.
  - 이자만 내는 회차(만기일시, 거치식의 거치 중 — `loan_projection_service.grace_left`)는 월납입금액까지를 이자로 본다.
  - 대출이나 금액이 바뀔 때만 다시 계산한다. 잔액 조정은 거래 저장과 같은 커밋, 대출 행을 잠근 뒤.
  - 반복거래 자동 생성 때 연결할 수 없게 된 대출은 연결 없이 만든다(비활성 상품과 같은 규칙).
  - CSV에는 싣지 않는다. 대출 수정은 잔액을 직접 고쳤을 때만 보낸다(`balance=None`이면 유지).
- **거래 출처(`Transaction.source`)**: `manual`(화면 입력 — `create_transaction` 기본값) · `import`(`transaction_import_service._create_group`) · `recurring`(`recurring_service.generate_due_transactions`). 되돌리기는 스냅샷 값을 유지한다. 새 생성 경로를 만들면 값을 정한다. 2026-11 이전 가져오기분은 구분할 수 없어 `manual`이다(마이그레이션 `b9d3f6a2c8e5`).
