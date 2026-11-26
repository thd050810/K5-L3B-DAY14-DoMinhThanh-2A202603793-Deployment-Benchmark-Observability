# Benchmark & Observability Report — Day 14

**Họ tên** Đỗ Minh Thành

**Ngày chạy** 26/11/2026 (GMT+7)

**Môi trường** MacBook Apple M2, Docker Desktop với 7 CPU ảo và khoảng 7,75 GiB RAM.

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Mock LLM mất khoảng 150–250 ms một call. Ngưỡng 500 ms chừa chỗ cho retrieval và mạng, nhưng vẫn bắt được tail latency 1.5 s |
| Error rate `/ask` | < 2 % | Upstream mặc định lỗi 1%. Mức 2% cho phép dao động nhưng bắt được sự cố thật (`MOCK_ERROR_RATE=0.2`) |
| Accuracy trên golden dataset | ≥ 85 % | v1 đạt 4%, v2 đạt 91%. Ngưỡng 85% chặn được việc quay về v1 hoặc mất KB, đồng thời đây là ngưỡng của CI gate |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### Exercise 7.1 — Đọc metrics

Sau một lần gọi `POST /ask` trên v2, `/metrics` có các dòng sau:

```text
# TYPE http_requests_total counter
http_requests_total{method="POST",route="/ask",status="200"} 1.0
# TYPE agent_info gauge
agent_info{model="mock-llm-small",version="v2"} 1.0
# TYPE agent_question_length_chars histogram
agent_question_length_chars_count 1.0
agent_question_length_chars_sum 40.0
```

Counter đếm request, gauge ghi thông tin model và version đang chạy, histogram ghi độ dài 40 ký tự vào các bucket. Nếu dùng URL thô làm label `route`, mỗi URL lạ có thể tạo một time series mới. Dùng route template và gộp các URL sai thành `unmatched` giúp kiểm soát số series và chi phí lưu trữ, truy vấn.

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.05 | 192.2 | 225.7 | 1686.0 | 0.67% | ✅ PASS |
| 10 | 39.05 | 192.4 | 221.2 | 1676.1 | 0.33% | ✅ PASS |
| 50 | 107.56 | 194.9 | 240.3 | 1706.1 | 1.33% | ✅ PASS |
| 100 | 62.72 | 330.4 | 3267.6 | 3578.6 | 1.67% | ❌ FAIL (p95) |

Nguồn: `reports/load_v2_c{1,10,50,100}.json`, mỗi mức 300 request.

**Nhận xét.** RPS tăng từ 4,05 đến 107,56 khi concurrency tăng từ 1 lên 50. p95 ở ba mức 1, 10 và 50 đều dưới 500 ms, trong khi p99 đã khoảng 1,7 s do các request chậm. Ở concurrency 100, RPS giảm còn 62,72, p95 lên 3.267,6 ms và p99 lên 3.578,6 ms. Error rate vẫn dưới 2%, nhưng p95 làm bài test trượt SLO. Kết quả cho thấy hệ thống không duy trì được hiệu năng ở mức tải này. Cần đo thêm từng bước để xác định request chờ ở đâu.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 190.8 | 220.0 | 228.6 |
| 0.03 (mặc định) | 220.8 | 219.5 | 1704.1 |
| 0.1 | 299.3 | 1680.5 | 1714.4 |

Nguồn: `reports/load_v2_slow_{0,0.03,0.1}.json`, 300 request, concurrency 20.

**Nhận xét:** Percentile nhạy nhất với request chậm. Khi tỉ lệ chậm là 3%, avg chỉ tăng 30 ms, p95 gần như không đổi, nhưng p99 nhảy từ 229 ms lên 1704 ms. Khi tỉ lệ chậm là 10%, vượt quá 5% thì p95 cũng vọt lên 1.7 s, trong khi avg vẫn chỉ là 299 ms và trông "ổn". Nếu đặt SLO theo average thì 10% user chờ 1.7 s mà không ai biết. Vì vậy SLO cần đặt theo p95 hoặc p99.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.35% (1/23) | 91.3% (21/23) | 100% (23/23) |
| Avg tokens / câu | 56.3 | 108.7 | 113.7 |
| Tổng cost (USD) | 0.000393 | 0.000756 | 0.000790 |
| Cost / câu đúng (USD) | 0.000393 | 0.0000360 | 0.0000344 |
| Latency p95 (ms) | 181.7 | 223.3 | 226.2 |
| Quality gate | ❌ FAIL (min 80%) | ✅ PASS (min 80%) | ✅ PASS (min 100%, không regression) |

Nguồn: `reports/eval_v1.json`, `eval_v2.json`, `eval_v2_fixed.json`. Các file v1 và v2 ban đầu dùng ngưỡng 80%. Báo cáo sau khi sửa dùng ngưỡng 100% và đối chiếu với baseline v2 ban đầu.

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| security-02 | token, hết hạn, chữ ký | Thêm entry KB với key `jwt`: JWT là token có chữ ký số và thời điểm hết hạn, còn API key thì không tự hết hạn |
| scaling-03 | cpu, memory, custom metrics | Thêm entry KB với key `hpa`, `kubernetes`, `autoscal`: HPA scale số pod theo CPU, memory hoặc custom metrics |

Cả hai câu ban đầu không match keyword nào trong KB nên rơi vào câu trả lời generic. Đã sửa trong cả `develop/utils/mock_llm.py` và `production/utils/mock_llm.py`.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:** v2 tốn gần gấp đôi token (+93%) và chi phí, p95 chậm hơn khoảng 42 ms vì có bước retrieval và prompt dài hơn. Bù lại, accuracy tăng từ 4% lên 91%. Tính theo cost trên mỗi câu đúng thì v2 rẻ hơn v1 khoảng 11 lần. Thêm tài liệu vào KB chỉ làm token tăng 5%, đổi lại đạt 100%. Kết luận: chọn agent theo cost trên mỗi câu đúng chứ không theo cost trên mỗi request.

Job `quality-gate` trong `.github/workflows/eval.yml` chạy khi có PR và yêu cầu `--min-accuracy 0.85`. Nếu accuracy dưới ngưỡng, script trả exit code 1 và job thất bại. Đặt job là required status check để GitHub chặn merge khi job thất bại.

---

## 4. Observability stack (production)

### 4.1 Dashboard và Exercise 7.4

- [Grafana khi có tải](screenshots/grafana-dashboard.png)
- [Trace chậm trong Jaeger](screenshots/jaeger-slow-trace.png)
- [Trace lỗi và event exception trong Jaeger](screenshots/jaeger-error-trace.png)
- [Hai alert cùng firing trên Prometheus](screenshots/prometheus-alert-firing.png)

Ảnh Grafana chụp lúc cả hai alert đang firing cho thấy **65,3 req/s**, **18,91% lỗi** và **p95 720,79 ms**. Các câu trả lời dưới đây dùng một mẫu Prometheus sớm hơn trong cùng lần chạy, lúc **23:20:43 GMT+7** với **64,03 req/s** và **19,88% lỗi**.

1. **p95 705,7 ms, avg 447,2 ms**, chênh khoảng 258,6 ms. Request chậm kéo phần đuôi lên, trong khi trung bình pha cả request nhanh và lỗi trả sớm.
2. Panel **Requests/s theo instance** đo **32,02** và **32,00 req/s** qua hai agent. Tại thời điểm lấy mẫu, Nginx chia tải gần đều.
3. Panel **Tokens/s** đo **3.743,3 input tokens/s** và **2.051,1 output tokens/s**. Câu hỏi cùng context retrieval tạo prompt dài hơn câu trả lời. Trace chậm có 73 input tokens và 40 output tokens.
4. `curl -i http://127.0.0.1:19080/metrics` trả **404**. Nginx chặn đường dẫn metrics ở cổng public, còn Prometheus scrape trực tiếp trên mạng nội bộ.

### 4.2 Thí nghiệm cảnh báo

Bật đồng thời cấu hình A và C trên một stack riêng với 2 agent và 30 luồng gửi request. Thời gian được tính từ lúc bắt đầu đưa cấu hình vào chạy, lúc **23:18:51 GMT+7**, đến lần đầu API Prometheus trả `firing`. API được kiểm tra khoảng mỗi giây. Thời gian bao gồm khởi động stack, scrape và thời gian `for` của rule.

| # | Thay đổi | Alert firing | Thời gian từ lúc đổi | Panel |
|---|---|---|---:|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 86.9 s | Error rate, **20,2%** khi phát hiện |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` | 146.7 s | Cost burn rate, **45,18 USD/giờ** khi phát hiện |

Prometheus yêu cầu error rate vượt 5% trong 1 phút và cost burn rate vượt 2 USD/giờ trong 2 phút. `promtool test rules` trả `SUCCESS` với file `prometheus/alert_rules_test.yml`.

**Thí nghiệm E.** Quay về v1 có thể vẫn trả HTTP 200 nhanh, nhưng bỏ retrieval làm accuracy giảm từ 91,3% của v2 trước khi sửa xuống 4,35% của v1 trong eval. Chạy golden dataset trong CI và chạy câu hỏi chuẩn định kỳ trên production. Cảnh báo khi accuracy xuống dưới ngưỡng hoặc kết quả đánh giá bị regression. Đối chiếu kết quả với version đang phục vụ.

### 4.3 Debug bằng trace

Trace chậm trong Jaeger có ID `8e53f8de1ed846d94ada8d730ca081d8`. Request mất **2013.6 ms**. Trong các bước xử lý, span `chat mock-llm-large` mất **1987.1 ms**, chiếm **98.7%** tổng thời gian. Log `llm_call` có cùng `trace_id`:

```json
{"ts": "2026-11-26T16:20:49.391211+00:00", "level": "INFO", "service": "observable-agent", "instance": "a78dd6e88bca", "event": "llm_call", "trace_id": "8e53f8de1ed846d94ada8d730ca081d8", "span_id": "3cf2d24d1e6dc1c0", "request_id": "bb08537e2309", "model": "mock-llm-large", "agent_version": "v2", "input_tokens": 73, "output_tokens": 40, "cost_usd": 0.000583, "llm_ms": 1985.5}
```

Trace lỗi `e45c739ae0c33321fcc5a7cab92258c6` trả HTTP **503** sau **260.8 ms**. Span `chat mock-llm-large` có event `exception` kiểu `utils.mock_llm.LLMError`. Log tương ứng:

```json
{"ts": "2026-11-26T16:20:05.582229+00:00", "level": "INFO", "service": "observable-agent", "instance": "fc4135412d89", "event": "llm_error", "trace_id": "e45c739ae0c33321fcc5a7cab92258c6", "span_id": "7e517abebd1a3049", "request_id": "3b276e114690", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Số đo dùng hàng `POST /ask` của từng CSV để giữ cùng endpoint với SLO. Hàng `Aggregated` còn gồm các lần gọi `GET /health`.

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---:|---:|---:|---:|---:|
| 1 | 59.96 | 190 | 240 | 1700 | 67/7160 (0.94%) |
| 3 | 59.54 | 200 | 270 | 1700 | 67/7117 (0.94%) |

Nguồn: [scale_1_stats.csv](benchmark-results/scale_1_stats.csv), [scale_3_stats.csv](benchmark-results/scale_3_stats.csv). Hai file `*_failures.csv` ghi toàn bộ 67 lỗi của mỗi lượt là HTTP 503.

**Kết quả.** Tăng từ 1 lên 3 instance làm p95 tăng 30 ms trong lần đo này. RPS gần bằng nhau và p99 vẫn 1.700 ms. Với 100 users và cùng cách phát tải, kết quả chưa cho thấy 1 instance hết công suất. Khoảng chờ giả lập của LLM vẫn tồn tại khi thêm replica. Trace ở mục 4.3 minh họa một request chậm do bước gọi LLM trong lần chạy thí nghiệm alert riêng.

---

## 6. Kết luận

1. Đo p95 và p99 cùng throughput để thấy rõ tải mà agent vẫn đáp ứng được SLO. Concurrency 100 đã làm v2 vượt ngưỡng p95.
2. Dùng accuracy và cost trên mỗi câu đúng để so sánh agent. Sau khi cập nhật knowledge base, v2 đạt 23/23 và không có regression.
3. Dùng metric để phát hiện sự cố và dùng trace đi kèm log JSON để tìm bước gây chậm hoặc lỗi. Thêm replica hữu ích khi nút thắt nằm ở năng lực phục vụ của các instance.

Nếu đưa agent lên production, bổ sung metric accuracy từ câu hỏi kiểm tra định kỳ và cảnh báo khi accuracy xuống dưới 85%. Bổ sung metric 5xx tại Nginx để bắt cả lỗi upstream timeout mà ứng dụng chưa ghi nhận.
