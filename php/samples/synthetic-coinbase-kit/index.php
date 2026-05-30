<?php
// Fake brand page for the sandbox demo. It looks enough like a kit to analyze,
// but it never sends data anywhere. Boring on purpose.
$brand = 'Coinbase';
?>
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title><?php echo htmlspecialchars($brand, ENT_QUOTES, 'UTF-8'); ?> verification</title>
</head>
<body>
  <form method="post" action="collect.php">
    <label>Email <input name="email" type="email"></label>
    <label>Password <input name="password" type="password"></label>
    <button type="submit">Verify</button>
  </form>
</body>
</html>
