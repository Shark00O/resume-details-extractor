"""Signs a file with a certificate from the Windows certificate store. Usage: sign.py THUMBPRINT FILE

Windows asks for the certificate's password or token itself, if there is one. It never passes through this script.
"""
import re
import subprocess
import sys

thumb, name = sys.argv[1].replace(" ", ""), sys.argv[2]
if not re.fullmatch(r"[0-9A-Fa-f]{40}", thumb):
    sys.exit("the thumbprint must be 40 letters and digits")
ps = ("$c = Get-ChildItem Cert:\\CurrentUser\\My, Cert:\\LocalMachine\\My -CodeSigningCert | Where-Object Thumbprint -eq $args[0] | Select-Object -First 1; if (-not $c) { 'certificate not found'; exit 1 };"
      "$s = Set-AuthenticodeSignature -LiteralPath $args[1] -Certificate $c -HashAlgorithm SHA256 -TimestampServer 'http://timestamp.digicert.com'; $s.Status; if ($s.Status -ne 'Valid') { exit 1 }")
sys.exit(subprocess.run(["powershell", "-NoProfile", "-Command", "& {" + ps + "}", thumb, name]).returncode)
