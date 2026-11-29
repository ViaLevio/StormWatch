type NotificationResult = "shown" | "error" | "unconfirmed";

export function waitForNotification(notification: EventTarget, timeoutMs = 5000): Promise<NotificationResult> {
  return new Promise((resolve) => {
    function finish(result: NotificationResult) {
      clearTimeout(timeout);
      notification.removeEventListener("show", onShow);
      notification.removeEventListener("error", onError);
      resolve(result);
    }
    const onShow = () => finish("shown");
    const onError = () => finish("error");
    const timeout = setTimeout(() => finish("unconfirmed"), timeoutMs);
    notification.addEventListener("show", onShow);
    notification.addEventListener("error", onError);
  });
}
