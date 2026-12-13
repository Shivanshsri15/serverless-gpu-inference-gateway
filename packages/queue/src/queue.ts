import type { QueueMessage } from "@sgig/shared-contracts";

/** Message returned by dequeue, including a handle for ack/fail. */
export interface DequeuedMessage {
  /** Opaque handle identifying the in-flight message (SQS receiptHandle analogue). */
  receiptHandle: string;
  body: QueueMessage;
}

/**
 * Replaceable job queue. Phase 1: LocalFileQueue.
 * Later: SQS without changing callers.
 */
export interface Queue {
  enqueue(message: QueueMessage): Promise<void>;
  /** Returns null when the queue is empty. */
  dequeue(): Promise<DequeuedMessage | null>;
  /** Acknowledge successful processing; removes the in-flight message. */
  ack(receiptHandle: string): Promise<void>;
  /** Mark processing as failed; moves the message to a failed area. */
  fail(receiptHandle: string, reason?: string): Promise<void>;
}
