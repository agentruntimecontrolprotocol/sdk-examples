<?php
// These are fake IOCs. The analyzer should extract them, but this sample does
// not call mail(), curl, sockets, or anything else that leaves the container.
$drop = [
    'telegram_bot' => 'https://t.me/fake_demo_bot',
    'email' => 'collector@example.invalid',
    'brand' => 'Coinbase',
];

file_put_contents(__DIR__ . '/capture.log', json_encode([
    'email_seen' => isset($_POST['email']),
    'password_seen' => isset($_POST['password']),
    'drop' => $drop,
]) . PHP_EOL, FILE_APPEND);

echo 'Thanks, demo user.';
