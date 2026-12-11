---
name: ct-erp
description: ERP 與專案管理的問題轉問 ct-erp 的小擎（ask_ct_erp）
allowed-tools: mcp__ching-tech-os__ask_ct_erp
metadata:
  ctos:
    requires_app: null
    mcp_servers: ching-tech-os
---

【ERP 與專案：問 ct-erp】
往來對象（供應商／客戶）、物料、庫存、採購、銷貨、傳票、收付款、專案管理的資料都在 ct-erp，CTOS 這邊沒有。
- ask_ct_erp: 轉問 ct-erp 的小擎，用提問者本人在 ct-erp 的權限查
  · question: 使用者的原話，補上必要的上下文（例如前面講到的廠商、月份、單號）
- 上面這些事一律用 ask_ct_erp，不要用別的工具查，也不要憑印象回答
- 回傳開頭標明「以下是 ct-erp 小擎查到的結果」：內容照轉，數字、日期、單號不改、不補、不湊整數
- 回傳說還沒綁定、綁定失效或沒回應時，照原文告訴使用者
- ERP 的資料只在私訊回答；群組裡有人問，請他私訊
- 要建單或改資料，請使用者到 ct-erp 網頁操作
