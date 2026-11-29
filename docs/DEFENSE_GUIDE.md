# Hướng dẫn bảo vệ đồ án

> Tài liệu này giúp trình bày đúng những gì hệ thống đã làm và những gì chưa làm. Đây là hệ thống demo học thuật có nhiều khái niệm phân tán; không giới thiệu nó là nền tảng đã sẵn sàng vận hành production.

## 1. Giới thiệu trong 30 giây

“Đây là hệ thống quản lý nghiệp vụ logistics ABC, hỗ trợ quản lý khách hàng, hợp đồng, bảng giá, sản lượng, hóa đơn, quy trình phê duyệt và theo dõi lô hàng. Hệ thống được tách thành các dịch vụ có API và cơ sở dữ liệu riêng. Các cập nhật liên dịch vụ không dùng một giao dịch toàn cục: hệ thống dùng transactional outbox, Kafka cho sự kiện, callback có retry bền vững cho trạng thái phê duyệt, và consumer deduplication để xử lý việc gửi lại an toàn hơn.”

## 2. Sơ đồ giải thích nhanh

```mermaid
flowchart LR
    U[Nhân viên / Quản lý / Kế toán] --> FE[React web app]
    FE --> GW[API Gateway<br/>JWT, RBAC, request ID]
    GW --> C[Contract Service<br/>Contract DB]
    GW --> P[Pricing Service<br/>Pricing DB]
    GW --> O[Operation Service<br/>Operation DB]
    GW --> B[Billing Service<br/>Billing DB]
    GW --> W[Workflow Service<br/>Workflow DB]
    W -->|transactional callback queue| C
    W -->|signed REST callback| P
    W -->|signed REST callback| B
    C -->|local outbox| K[(Kafka)]
    O -->|local outbox| K
    W -->|local outbox| K
    K --> N[Notification Service]
    K --> A[Audit Service]
    R[(Redis)] -. nonce / cache / rate limit .- GW
```

Một repo không đồng nghĩa một dịch vụ: các service có ranh giới triển khai và quyền sở hữu dữ liệu riêng, nhưng project hiện là monorepo và còn dùng thư viện Python chung. Khi bảo vệ, gọi đây là kiến trúc microservice ở quy mô đồ án/prototype, không tuyên bố đã đạt mọi tiêu chí của hệ thống doanh nghiệp.

## 3. Kịch bản demo 5 phút

1. **Nêu vấn đề:** nghiệp vụ logistics liên kết hợp đồng, bảng giá, sản lượng và thanh toán; nếu các bộ phận cập nhật thủ công thì khó theo dõi ai duyệt và trạng thái nào mới nhất.
2. **Đăng nhập bằng tài khoản demo** theo README, mở Dashboard và chỉ ra các khu vực nghiệp vụ. Không dùng tài khoản demo cho dữ liệu thật.
3. **Mở một hợp đồng hoặc bảng thanh toán:** giải thích quan hệ giữa nghiệp vụ và workflow. Dùng bản ghi demo có sẵn để tránh làm thay đổi dữ liệu quan trọng.
4. **Mở trang phê duyệt:** chỉ ra người/role được giao, lịch sử hành động và kiểm soát phiên bản khi hai approver thao tác đồng thời.
5. **Mở Shipment Visibility:** giải thích milestone, ETA/risk rule, customer scope và nguồn dữ liệu. Phân biệt fixture/provider simulation với dữ liệu live của FedEx hoặc cảm biến thật.
6. **Mở Event Observatory:** giải thích outbox pending/dead letter, callback pending/dead letter và Kafka consumer lag. Nêu đây là health probe/operational view, chưa phải distributed tracing hay SLA dashboard.
7. **Kết thúc bằng giới hạn có chủ đích:** demo Kafka/PostgreSQL/Redis đơn nút; e-sign VNPT, carrier, IdP và sensor chưa được kiểm chứng bằng tenant/thiết bị thật.

Nếu web đang được giữ dừng, chỉ bật lại theo quy trình chạy local trong README sau khi chủ đồ án quyết định trình diễn. Tài liệu này không tự khởi động stack hoặc thay đổi dữ liệu.

## 4. Ánh xạ kiến thức môn Ứng dụng phân tán

| Khái niệm | Thể hiện trong project | Cách diễn giải chính xác |
|---|---|---|
| Service boundary | Gateway, Contract, Pricing, Billing, Operation, Workflow, Notification, Audit, E-Sign | Các service giao tiếp qua API/event; database ownership tách riêng. Một số luồng vẫn gọi REST đồng bộ. |
| Database per service | PostgreSQL DB/role riêng cho từng domain service | Không có join xuyên DB; đồng bộ cần API/event và chấp nhận nhất quán cuối cùng ở một số luồng. |
| Transactional outbox | Bản ghi nghiệp vụ và event cùng local transaction | Tránh commit DB thành công nhưng event chưa được ghi vào outbox. Relay Kafka vẫn có thể publish trùng quanh ranh giới DB/Kafka. |
| At-least-once delivery | Outbox relay retry, Kafka consumer retry và DLQ; callback workflow retry | Thông điệp có thể được gửi lại. Không gọi đây là exactly-once end-to-end. |
| Idempotency / deduplication | Event ID dedup ở consumer; callback owner chịu được callback lặp cùng kết quả; idempotency key trên một số HTTP write | Bảo vệ trong phạm vi các key/handler đã triển khai, không phải mọi API đều có exactly-once semantics. |
| Optimistic concurrency | Workflow version được kiểm tra khi approve | Hai thao tác cạnh tranh không âm thầm ghi đè; một request cũ nhận conflict. |
| Pessimistic coordination | Outbox worker claim bằng `FOR UPDATE SKIP LOCKED` và lease | Worker khác có thể xử lý bản ghi khác; lease cho phép thu hồi job bị bỏ dở. Đây không phải distributed lock tổng quát. |
| Eventual consistency | Workflow quyết định xong, callback sang service sở hữu chứng từ chạy nền | Có khoảng trễ hiển thị. Nếu callback lỗi, retry bền vững hoặc Admin replay dead letter. |
| Failure handling | Backoff, giới hạn attempt, dead letter, health metrics | Có đường xử lý lỗi; chưa chứng minh HA, tự chữa mọi lỗi hoặc recovery sau mất dữ liệu. |
| API Gateway / security | JWT/OIDC path, RBAC, signed internal assertion, request ID | Phân quyền và xác thực service-to-service; cần xác minh với IdP/infra thật trước khi triển khai. |

## 5. Luồng phê duyệt phân tán: nói thế nào cho đúng

1. Workflow Service ghi quyết định approve/reject/revision, action log, audit/event outbox và callback delivery row trong một giao dịch cục bộ.
2. Khi giao dịch đó commit, quyết định workflow đã được lưu. Nó không chờ Billing/Contract Service cùng commit trong một distributed transaction.
3. Relay claim callback row với lease rồi gọi service sở hữu chứng từ qua signed REST.
4. HTTP success đánh dấu callback delivered; lỗi được retry theo exponential backoff (2 giây đến 1 giờ), tối đa 12 lần.
5. Sau 12 lần, record vào `DEAD_LETTER`; Admin có thể xem và yêu cầu replay. Hành động replay được ghi vào audit outbox.

**Câu cần tránh:** “Saga đã hoàn chỉnh”, “exactly once”, “không thể mất event”, “đã sẵn sàng production”. Callback relay là forward recovery bền vững cho một luồng cụ thể; chưa có Saga tổng quát với compensation và reconciliation đầy đủ.

## 6. Câu hỏi thường gặp

### “Kafka bị tắt thì sao?”

Event đã ghi vào outbox vẫn nằm trong DB của service và relay sẽ thử lại khi Kafka hoạt động. Tuy nhiên topology demo dùng một broker; hỏng broker hoặc mất volume có thể làm gián đoạn/mất khả năng đọc dữ liệu. `acks=all` trên một broker không tạo HA.

### “Sao không dùng một transaction cho tất cả database?”

Mỗi service sở hữu DB của nó. Transaction cục bộ giảm phụ thuộc và tránh join dữ liệu xuyên domain; đổi lại, thao tác liên dịch vụ có trạng thái trung gian và cần retry, idempotency, audit, quan sát lỗi.

### “Có exactly-once không?”

Không. Producer idempotence giảm duplicate trong một producer session, consumer deduplicate theo event ID, còn ranh giới giữa commit DB và Kafka vẫn có thể tạo duplicate. Thiết kế phải chịu được at-least-once.

### “Đây có phải Saga không?”

Workflow phê duyệt có durable callback queue và forward recovery. Đây chưa phải một Saga coordinator tổng quát: project chưa định nghĩa compensation command cho mọi bước nghiệp vụ, chưa bảo đảm rollback toàn chuỗi và chưa có quy trình reconciliation hoàn chỉnh.

### “Nếu callback owner đã commit nhưng response bị timeout thì sao?”

Workflow Service có thể gửi lại. Owner cần xử lý idempotent cho cùng kết quả. Callback queue ghi kết quả giao nhận sau khi nhận response, nên đây là lý do at-least-once; không được giả định một lần gọi tương đương một lần thực thi.

### “E-sign có ký thật không?”

Chưa khẳng định. Luồng demo/mock được phân biệt với adapter VNPT; chưa có tenant VNPT để xác minh API, callback bảo mật, file đã ký và tính pháp lý.

### “Có thể dùng cho doanh nghiệp ngay không?”

Chưa. Cần tenant IdP/VNPT/carrier, HA cho PostgreSQL/Kafka/Redis, cấu hình secret/TLS/network policy, pentest, load test theo SLO, kiểm thử backup/restore, vận hành cảnh báo/runbook và kiểm chứng pháp lý dữ liệu.

## 7. Tài liệu để mở khi bảo vệ

- [Architecture](./ARCHITECTURE.md): sơ đồ, luồng request và giới hạn kiến trúc.
- [Service map](./SERVICE_MAP.md): trách nhiệm và đường dẫn các service.
- [Production readiness](./PRODUCTION_READINESS.md): các gate thực tế chưa đóng.
- [README](../README.md): cài đặt local, tài khoản và lệnh chạy demo hiện hành.
