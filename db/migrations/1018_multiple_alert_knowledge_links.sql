ALTER TABLE knowledge_alert_links DROP CONSTRAINT knowledge_alert_links_pkey;
ALTER TABLE knowledge_alert_links ADD PRIMARY KEY (org_id, alert_rule, document_id);
