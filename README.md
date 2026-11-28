# kicktipp-bot

This script can automatically enter tips into Kicktipp based on the quotes of the bookmakers. It is written in Python and uses Selenium to interact with the website.

If you are enjoying this project, consider [buying me a coffee](https://buymeacoffee.com/antonengelhardt) :)

## Run

Copy the contents of the `.env.example` file into a new file called `.env` and fill in the values.

### Python

If you use the [fish shell](https://fishshell.com/), you can use the `envsource .env` command, from [this GitHub Gist](https://gist.github.com/nikoheikkila/dd4357a178c8679411566ba2ca280fcc) to load the environment variables.

```bash
# Install dependencies
pip install -r requirements.txt

# Run the script
python run.py

# Headless mode
python run.py --headless
```

### Docker

Install Docker and run the following commands.

```bash
# Get Image
docker pull ghcr.io/antonengelhardt/kicktipp-bot:amd64

# Run Container and set your env variables
docker run \
-it \
--name kicktipp-bot \
--platform linux/amd64 \
--env-file .env \
-e TZ=Europe/Berlin \
ghcr.io/antonengelhardt/kicktipp-bot:amd64
```

or deploy with Kubernetes.

## Environment Variables

| Variable                       | Description                                                          | Example                                                           | Required |
| ------------------------------ | -------------------------------------------------------------------- | ----------------------------------------------------------------- | -------- |
| `KICKTIPP_LOGIN_COOKIE`        | Value of the `login` cookie of a browser session, see [Login](#login) | `AbC123...`                                                       | Yes, or email and password |
| `KICKTIPP_EMAIL`               | Your Kicktipp email, used if no login cookie works                   | `email@example.com`                                               | Yes, or login cookie |
| `KICKTIPP_PASSWORD`            | Your Kicktipp password, used if no login cookie works                | `password`                                                        | Yes, or login cookie |
| `KICKTIPP_SESSION_FILE`        | JSON file that keeps the latest login cookie between runs            | `/data/session.json`                                              | No       |
| `KICKTIPP_TURNSTILE_TIMEOUT`   | Seconds to wait for the Turnstile check on the login form            | `30`                                                              | No       |
| `KICKTIPP_NAME_OF_COMPETITION` | The name of the competition you want to tip for                      | `mycoolfriendgroup`                                               | Yes      |
| `KICKTIPP_HOURS_UNTIL_GAME`    | The script will tip games which start in the next x hours            | `24`                                                              | No       |
| `KICKTIPP_RUN_EVERY_X_MINUTES` | The script will run every x minutes                                  | `60`                                                              | No       |
| `OVERWRITE_TIPS`               | If set to `true`, tips for already tipped games will be overwritten. | `false`                                                           | No       |
| `CHROMEDRIVER_PATH`            | The path to the chromedriver binary                                  | `/usr/bin/chromedriver`                                           | No       |
| `ZAPIER_URL`                   | The URL of your Zapier Webhook                                       | `https://hooks.zapier.com/hooks/catch/123456/abcdef/`             | No       |
| `NTFY_URL`                     | The URL of your NTFY Webhook                                         | `https://ntfy.your-domain.com`                                    | No       |
| `NTFY_USERNAME`                | The username for your NTFY Webhook                                   | `username`                                                        | No       |
| `NTFY_PASSWORD`                | The password for your NTFY Webhook                                   | `password`                                                        | No       |
| `WEBHOOK_URL`                  | The URL of some generic webhook.                                     | `https://your-home-assistant-url.com/api/webhook/your-webhook-id` | No       |
| `GROUP_NOTIFICATIONS`          | If set to `true`, all notifications are grouped into one webhook call at the end of each run. | `false`                                                           | No       |
| `SENTRY_DSN`                   | The Sentry DSN for error reporting.                                  | `https://your-sentry-dsn.com`                                     | No       |
| `SENTRY_ENVIRONMENT`           | The Sentry environment for error reporting.                          | `production`                                                      | No       |
| `TZ`                           | The timezone for the container.                                      | `Europe/Berlin`                                                   | No       |

## Login

Kicktipp protects its login form with a Cloudflare Turnstile check. A headless
browser usually does not pass it, so the bot logs in like this:

1. With the login cookie stored in `KICKTIPP_SESSION_FILE`, if set.
2. With the login cookie from `KICKTIPP_LOGIN_COOKIE`.
3. With email and password through the login form. The bot waits up to
   `KICKTIPP_TURNSTILE_TIMEOUT` seconds for the Turnstile check and gives up
   with a clear error if it does not pass.

To get the login cookie, log in to kicktipp.de in your browser, open the
developer tools (Application/Storage -> Cookies -> `https://www.kicktipp.de`)
and copy the value of the cookie `login`. `login=<value>` works too.

With `KICKTIPP_SESSION_FILE` on a volume, the bot saves the cookie after every
successful login, so a refreshed cookie survives restarts. Once Kicktipp
rejects the stored and the configured cookie, set a new `KICKTIPP_LOGIN_COOKIE`.

## Sentry

If you want to use Sentry for error reporting, you can set the ENV Variable `SENTRY_DSN` to the DSN of your Sentry project. You can also set the ENV Variable `SENTRY_ENVIRONMENT` to the environment of your project.

## Notifications

If you want to receive a notification when the script tips for a match, you can use the Zapier or NTFY integration.

### Zapier

Please create a Zapier Account and set up the following Trigger: Custom Webhook. Please also make sure you set the ENV Variable `ZAPIER_URL` to the URL of your custom webhook. Then you can set up actions like sending an email or a push notification.

### NTFY

Set up your [ntfy](https://github.com/binwiederhier/ntfy?tab=readme-ov-file) server and set the ENV Variables `NTFY_URL`, `NTFY_USERNAME` and `NTFY_PASSWORD` to the values of your server. Create the topic `kicktipp-bot` and subscribe to it. Then you will receive a notification when the script tips for a match.

### Generic Webhook

Set up a webhook (e.g in [Home Assistant](https://www.home-assistant.io/integrations/webhook/)) and set the ENV Variable `WEBHOOK_URL` to the URL of your webhook. Then you will receive a notification when the script tips for a match.

## Related projects

- [kicktipp-bot-serverless](https://github.com/tbrodbeck/kicktipp-bot-serverless) (written by [tbrodbeck](https://github.com/tbrodbeck)) uses Playwright instead of Selenium and runs as a one time job, so that it can be scheduled by other tools like Cron
