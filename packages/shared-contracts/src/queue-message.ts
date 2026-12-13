/**
 * Message placed on the queue. Prompt and params live in the job store
 * so queue payloads stay small (SQS-friendly later).
 */
export interface QueueMessage {
  jobId: string;
}
