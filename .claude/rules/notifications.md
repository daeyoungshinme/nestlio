---
paths:
  - "app/services/*notification*.py"
  - "app/services/gmail_service.py"
  - "app/services/google_auth.py"
  - "app/services/email_templates.py"
  - "app/services/email_messages.py"
  - "app/services/event_reminder_service.py"
  - "app/services/invite_service.py"
  - "app/routers/notifications.py"
  - "app/scheduler/**"
  - "tests/**/*notification*.py"
---

# 알림·메일

## Google 연동 가드

- Google 연동은 Gmail 알림 메일 발송뿐이다(구글 캘린더 동기화·시트 가져오기는 토큰 유지비 대비 쓰임이 적어 2026-10 제거). `gmail_service`를 부르기 전에 `google_auth.is_connected()`를 확인한다. 미연결이면 `GoogleNotConnectedError`.
- 알림 메일은 `gmail_service.send_email`을 직접 부르지 않고 `notification_service.send_email_best_effort`를 거친다 — 가드 + `GoogleAuthError`/`GmailSendError`를 경고 로그로 흡수해 메일 실패가 인앱 알림이나 예약 잡을 막지 않게 한다.
  - 결과는 `"sent"`/`"skipped"`(미연결·토큰 만료 — 재시도 무의미)/`"failed"`(일시 오류)로 돌려주고, 대부분의 호출부는 무시하고 `notification_log_service.log_sent`를 남긴다.
  - 수신자를 좁힐 땐 `to=`(배우자 일정 알림이 행위자 제외).
  - 요청 처리 중에 보내는 알림(일정·할일 배우자 알림, 예산 경보)은 `queue_email_best_effort(..., background_tasks=)`로 수신자만 정하고 Gmail 호출은 응답 뒤 `BackgroundTasks`(자체 세션)로 미룬다 — 인앱 기록·dedup은 요청 안에서 남긴다.
  - `background_tasks`가 없으면(예약 잡) 바로 보낸다.
  - 제목·본문 문자열은 알림 한 줄·화면 링크면 `email_messages`(말단), 요약 메일 HTML(주간·월간·연말 결산)이면 `email_templates`에서 만든다(텍스트 본문은 인앱 `detail`로도 쓰인다).
  - 사용자가 직접 누른 테스트 메일은 반대로 `gmail_service.send_email`을 직접 불러 예외를 라우터까지 올린다.
  - 초대장도 `send_email`을 직접 부르지만 실패는 흡수해 `Invite.email_sent=False`로 남긴다(초대는 만들어지고 화면이 수락 링크를 복사하라고 안내한다 — `invite_service._send_invite_email`).
  - 테스트 메일은 정규 발송 기록(`log_sent`)을 남기지 않는다(남기면 그 주기 예약 발송이 dedup에 막힌다).
  - 메일 본문 HTML에 넣는 사용자 입력은 `email_templates._esc`로 이스케이프한다.
- 순환 의존·부팅 비용을 피하려고 함수 내부 지연 import를 쓰는 곳이 있다.

## 알림 dedup

- 같은 알림의 중복 발송은 `NotificationLog`(`notif_type` + 기간 키) 기록으로 막는다. 헬퍼(`already_sent`/`log_sent`, 목표 마일스톤용 `highest_crossed_milestone`/`milestone_already_logged`/`log_milestone`)는 다른 서비스를 import하지 않는 말단 모듈 `notification_log_service.py`에 있다(`notification_service`를 import하면 순환이 되는 모듈도 쓸 수 있게). 새 알림 종류도 이 패턴을 따른다.
- 배우자 지출 하루 요약(`partner_daily_spending`)은 dedup 키가 `YYYY-MM-DD:<사용자 id 앞 8자>`(`partner_daily_spending_key`)이고 `log_sent(read_by=기록한 사람, now=)`로 본인에게는 읽음으로 남긴다 — 기준은 집계 창 (어제 20:00, 오늘 20:00](`partner_daily_spending_window` — 자정으로 자르면 20시 이후 기록이 빠진다. 창이 **닫힌** 날만 남긴다 — 열린 날을 미리 남기면 그 뒤 기록이 영영 빠진다; 잡은 `log_missed_partner_daily_spending`으로 최근 3일을 채운다)에 기록한(`created_at`) 손 입력(`Transaction.source == "manual"`) 지출(반복거래 자동 생성·CSV 가져오기·저축 제외).
  - 메일은 보내지 않는다.
- 지난달 정산 알림(`settlement_reminder`, 토글 있음)은 키가 정산한 달(`YYYY-MM`)이라 그 달 정산을 마친 뒤 차액이 생겨도 다시 알리지 않는다. 문장은 `settlement_service.pending_message`(월간 요약 메일의 "부부 정산" 줄과 공유), 링크는 `email_messages.settlement_ledger_link`(가계부 `?settlement=YYYY-MM` — 알림함도 같은 곳으로 간다).
- 월간 요약 메일은 지난달 계획 대비 실적 아래에 올해 누적 한 줄(`annual_plan_service.progress_to_date` → `email_templates.annual_progress_line` — 1월~지난달 수입·지출 실적 / 계획(%), 계획 › 연간 머리글과 같은 계산; 1월 1일 메일은 지난해 한 해)을 넣는다. 그해 계획이 없으면 줄이 없다. 이어서 막 시작한 이번 달에 나갈 큰 지출(`upcoming_expense_service.month_items` → `email_templates.big_expense_lines`, 다섯 건까지)을 넣는다 — 계획 화면의 "다가오는 큰 지출"은 다음 달부터라 이번 달 몫은 메일이 알린다.
- 주간 요약 메일 맨 아래에는 막 시작한 이번 주(발송일부터 이레)에 자동으로 적힐 반복 수입·지출(`recurring_service.pending_occurrences` → `email_templates.week_recurring_lines` — 미리 적거나 건너뛴 회차는 빠진다, 6줄까지. 금액이 매번 다른 반복 내역은 "(예상)", 그게 든 합계는 "약")을 넣는다.
- 주간 요약 메일은 지난주 합계 아래에 "이번 달 지금까지"(발송일 기준 — 홈 "이번 달 흐름"과 같은 값)를 넣는다: 지난달 같은 날까지와 견준 생활비(`month_pace_service` → `email_templates.month_pace_line`, 더 썼으면 늘어난 카테고리)와 앞으로 쓸 수 있는 돈(`month_outlook_service` → `month_outlook_line`), 이번 주 생활비(`week_budget_service` → `week_budget_line` — 월요일이라 보통 몫·하루 금액만, 평균 기준이면 "(지난 3개월 평균 기준)", 달 예산을 이미 다 썼으면 그렇게). 견줄 기록·수입 계획·변동비 예산이 없으면 그 줄은 빠지고, 셋 다 없으면 칸도 없다.
- 연말 부부 결산(`year_review`, 별도 토글 없음 — 월간 요약 `email_monthly`를 따른다)은 1월 월간 요약 잡이 `send_year_review`로 지난해를 한 번 보낸다(키 = 그해 `YYYY`, 기록 없는 해는 건너뜀). 내용은 결산 화면과 같은 `year_review_service.build`, 링크는 `email_messages.year_review_link`(알림함도 `/year-review?year=`로 간다). 올해 연간계획이 아직 비어 있으면(`annual_plan_service.plan_year_to_start`) "{올해}년 계획 세우기" 링크(`email_messages.annual_plan_link`)를 함께 넣는다.
- 앱 오류(`app_error`)는 `error_event_service`가 남긴다 — 키는 날짜(`YYYY-MM-DD`), `related_id`는 `ErrorEvent.id`라 같은 오류는 하루 한 번. 알림 설정 토글 없음(`google_reauth`처럼 항상).
- 보험 갱신 알림(`insurance_renewal`, 토글 있음)은 키가 갱신일(`YYYY-MM-DD`)·`related_id`가 계약이라 갱신일을 다음 해로 고치면 다시 알린다. 시점은 `settings.insurance_renewal_alert_days`(30일)이고 절감 점검 화면에 보이는 기간(90·45일)과 별개다. 갱신일이 지난 채면 알릴 수 없으므로 점검 화면이 새 날짜를 넣으라고 안내한다(`renewal_date_passed`).
- 반복 내역 미리 알림(`recurring_reminder`, 토글 있음)은 반복 내역 폼의 "며칠 전에 알릴까요"(`reminder_days_before`, 0이면 끔, `RECURRING_REMINDER_MAX_DAYS` 31일까지만 본다)대로 적힐 날(주말·공휴일이면 옮긴 날) 전날까지 알림함에만 남긴다 — 메일은 주간 요약의 이번 주 예정 줄이 맡는다(`_notify_each_once(email=False)`). 회차는 `recurring_service.pending_occurrences`라 미리 적거나 건너뛴 회차는 빠지고, 키가 적힐 날(`YYYY-MM-DD`)·`related_id`가 반복 내역이라 알림함이 그날 가계부(`?date=`)로 잇는다.
- 지출 상한 챌린지 경고(`cap_challenge_warning`, 메일 없음 — 예산 경고와 같은 `threshold_alert` 토글)는 `notification_service.check_cap_challenge_alerts`가 진행 중인(기간 안·저장 상태 active) 상한 챌린지마다 쓴 돈이 상한의 80%(`goal_progress_service.CAP_WARNING_PCT`)를 처음 넘었을 때(키 `cap:warn`)와 상한을 넘었을 때(`cap:over`) 한 번씩 알림함에 남긴다(`related_id` = 목표 — 알림함이 목표 상세로 잇는다). 넘은 뒤엔 80% 경고를 따로 보내지 않는다. 지출 저장 직후(`alert_budget_after_transaction_save` — 그 카테고리를 묶은 챌린지만, 진행 중 상한 챌린지만 읽는 `goal_service.active_cap_challenges`)와 20시 안전망에서 돈다.
- 경조사 전날 알림(`gift_event_upcoming`, 토글 있음 — "돈·일정 알림" 묶음)은 20시 안전망이 마감하는 날의 다음 날에 있는 경조사 일정(`gift_ledger_service.upcoming_events` — 이름·종류가 있는 일정)을 일정마다 한 번 알림함에만 남긴다(메일 없음). 같은 사람에게 행사일 ±7일 안에 낸 돈을 이미 장부에 적었으면 빠진다. 문구(`email_messages.gift_event_upcoming_message`)는 그 사람에게 마지막으로 받은 돈, 받은 적이 없으면 낸 돈, 둘 다 없으면 "처음 주고받는 분이에요". 잡이 자정을 넘겨 밀려 돌면 "오늘"로 쓴다. 키가 행사 날짜(`YYYY-MM-DD`)·`related_id`가 일정이라 날짜를 옮기면 새 날 전날에 다시 알린다. 알림함 목록은 이 알림에 그 일정의 지금 사람 이름(`gift_person_name`, 지운 일정이면 null — 그런 알림이 있을 때만 한 번 읽는다)을 붙여 장부 그 사람 기록(`/gifts?person=`)으로 잇게 한다.
- 예적금 만기 알림(`savings_maturity`, 토글 있음)은 키가 `만기일:soon`(30일 전부터)·`만기일:due`(만기일, 잡이 밀려도 7일까지)라 다시 맡기며 만기일을 새로 넣으면 그 만기도 알린다. 보험 갱신과 같은 `notification_reminder_service._notify_each_once`(대상마다 한 번, 하나가 실패해도 나머지) — 날짜가 다가오면 알리는 새 알림도 여기에 얹는다.
- 대출 만기 알림(`loan_maturity`, 토글 있음)은 만기에 원금이 남는 대출만(`loan_projection_service.has_lump_at_maturity` — 만기일시·기타·미선택, 화면은 `utils/loanMaturity.ts`가 같은 기준). 만기는 대출연월 + 대출기간이라 달까지만 알고, 키는 `만기달:soon`(3개월 전부터)·`만기달:near`(1개월 전부터 그달까지).
- 통장 잔액 부족 알림(`low_balance`, 토글 있음)은 홈 카드와 같은 `balance_forecast_service.build`를 쓰고 키가 모자라게 되는 날(`YYYY-MM-DD`)·`related_id`가 계좌다. 잔액이 바뀌면 예상 날짜도 움직이므로 같은 키만 막지 않고, **알린 날이 지나기 전에는** 그 통장을 다시 알리지 않는다(`notification_log_service.ids_with_key_from`).
- 연말 공제 마감 알림(`deduction_deadline`, 토글 있음)은 12월에만, 키가 `해:soon`(1일부터)·`해:last`(26일부터)다. 금액은 연말정산 화면과 같은 계산을 `deduction_deadline_service.remaining`이 모으고, 본인 명의의 활성 연금·청약 상품이 있고 한도가 남은 사람만 담는다(가입 권유 안 함).
- 대출 완납 알림(`loan_paid_off`, 토글 없음)은 상환 거래로 잔액이 0이 된 대출에 켜진 상환 반복거래가 남아 있을 때만 — 키가 마지막으로 원금을 갚은 날짜·`related_id`가 대출이라 잔액을 고쳐 다시 0이 되면 또 알린다. 완납 뒤 자동 생성된 거래는 원금이 0이라 키를 바꾸지 않는다.
- dedup이 없는 "사건" 알림(`goal_cheer`, `partner_saving`, `big_expense`, `todo`, `event_change`, `transaction_question`·`transaction_answer`)은 `notification_log_service.log_event`로 남긴다 — `year_month`에 초 단위 ISO 시각(String(20)), 행동한 본인은 `NotificationRead`로 바로 읽음, 실패하면 롤백 후 raise(호출자가 best-effort로 흡수). `partner_saving`은 사용자가 직접 입력한 저축 거래(`POST /transactions`)에서만 남긴다 — 반복거래 자동 생성·CSV 가져오기는 알림함을 덮으므로 제외.
- 평소보다 큰 지출(`big_expense`, 토글 있음 — "부부 소식" 묶음)은 사건 알림이다(`big_expense_service.check`, 라우터 `POST /transactions`가 `check_best_effort`로 부른다). 대상은 화면에서 직접 적은(`source="manual"`) 지출 — 환불·저축·반복거래 자동 생성·CSV 가져오기 제외, 이레보다 오래된 날짜로 적은 지출도 뺀다(지난 기록을 옮겨 적는 중). 그 카테고리의 그 거래 날짜까지 6개월 지출(양수만, 저축상품 연결 제외, 출처는 가리지 않음)이 5건 이상이면 **중앙값 × 배수 이상이고 최소 금액 이상**, 5건 미만이면 **기록이 적을 때 금액 이상**(0이면 안 알림)일 때 남긴다 — 세 기준은 코칭 기준값(`big_expense_*`, 설정 › 고급 › 코칭 민감도). 두 사람인 가구만, `related_type="transaction"`·`related_id`가 거래라 알림함 "물어보기"가 가계부 `?ask=`로 그 거래의 물어보기 창을 연다. 메일은 보내지 않는다(배우자 지출 하루 요약과 겹침). 거래를 고쳐 커져도 다시 보지 않는다(생성만).
- 함께 사기 목록(`wish_item_service.notify_added_best_effort`/`notify_voted_best_effort`, 토글 `wish_item` — "부부 소식" 묶음)은 사건 알림이다: 물건을 올리면 `wish_item`(토글과 같은 이름), 남의 물건에 의견(좋아요·다시 생각해요)을 남기면 `wish_item_vote`(의견을 지운 것은 알리지 않음). `related_type="wish_item"`·`related_id`가 항목, 알림함만(메일 없음), 두 사람 가구일 때만. 문구는 `email_messages.wish_item_added_message`/`wish_item_vote_message`.
- 거래 확인 요청(`transaction_question_service.notify_asked`/`notify_answered`): 묻거나 답하면 상대에게 알림함(`transaction_question`·`transaction_answer`, `related_type`은 `transaction_question`, `related_id`는 질문 id) + 메일(건마다, 행동한 사람 제외). 토글은 `transaction_question` 하나가 둘 다 맡는다. 링크는 `email_messages.transaction_question_link`(가계부 `?question=`).
