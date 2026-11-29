import assert from "node:assert/strict";
import test from "node:test";
import { waitForNotification } from "../src/notification.ts";

test("a notification request needs a browser event to confirm delivery", async () => {
  const notification = new EventTarget();
  const result = waitForNotification(notification);
  notification.dispatchEvent(new Event("show"));
  assert.equal(await result, "shown");
});

test("reports browser rejection and missing confirmation separately", async () => {
  const notification = new EventTarget();
  const result = waitForNotification(notification);
  notification.dispatchEvent(new Event("error"));
  assert.equal(await result, "error");
  assert.equal(await waitForNotification(new EventTarget(), 5), "unconfirmed");
});
