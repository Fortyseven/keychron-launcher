https://launcher.keychron.com/ is a website used to configure Keychron keyboards via web browsers.

# Phase 1
Archive this entire site (launcher.keychron.com), locally, pulling down every piece of directly relevant code so that we can reverse engineer it and create a Rust replica.

This is necessary to allow Keychron users to configure their keyboards without requiring internet access, and for a potential future where the website is no longer available.

# Phase 2
We need to break down how the tool works, fully document our findings, perform some very basic smoke tests outside the browser environment, and then in a second phase, we can build.

# Phase 3
We'll design a TUI or GUI tool to replicate the site's features. Let's discuss that further when we find out what that might look like, feature-wise.
