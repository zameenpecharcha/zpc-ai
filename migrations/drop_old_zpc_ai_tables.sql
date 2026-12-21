-- One-off cleanup: the matching flow now uses only zpc_ai.post_notification_history.
DROP TABLE IF EXISTS zpc_ai.requirements;
DROP TABLE IF EXISTS zpc_ai.preferences;
DROP TABLE IF EXISTS zpc_ai.notifications;
DROP TABLE IF EXISTS zpc_ai.chat_requests;
DROP TABLE IF EXISTS zpc_ai.threads;
DROP TABLE IF EXISTS zpc_ai.professionals;
DROP TABLE IF EXISTS zpc_ai.listings;
DROP TABLE IF EXISTS zpc_ai.blocks;
DROP TABLE IF EXISTS zpc_ai.admin_state;
