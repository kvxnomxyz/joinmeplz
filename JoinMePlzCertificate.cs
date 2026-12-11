using System;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;

namespace Impostor.Server
{
    internal static class JoinMePlzCertificate
    {
        public static void Create(string directory)
        {
            Directory.CreateDirectory(directory);
            string pfx = Path.Combine(directory, "localhost.pfx");
            string pass = Path.Combine(directory, "certificate-password.txt");
            string publicCert = Path.Combine(directory, "localhost.cer");
            if (File.Exists(pfx) || File.Exists(pass) || File.Exists(publicCert))
                throw new IOException("TLS files already exist. Reuse them or select a clean certificate directory.");
            using var rsa = RSA.Create(2048);
            var request = new CertificateRequest("CN=JoinMePlz localhost", rsa, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
            request.CertificateExtensions.Add(new X509BasicConstraintsExtension(false, false, 0, true));
            request.CertificateExtensions.Add(new X509KeyUsageExtension(X509KeyUsageFlags.DigitalSignature | X509KeyUsageFlags.KeyEncipherment, true));
            var usage = new OidCollection();
            usage.Add(new Oid("1.3.6.1.5.5.7.3.1"));
            request.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension(usage, false));
            var names = new SubjectAlternativeNameBuilder();
            names.AddDnsName("localhost");
            names.AddIpAddress(IPAddress.Loopback);
            request.CertificateExtensions.Add(names.Build());
            using var cert = request.CreateSelfSigned(DateTimeOffset.UtcNow.AddMinutes(-5), DateTimeOffset.UtcNow.AddYears(1));
            string password = Convert.ToHexString(RandomNumberGenerator.GetBytes(24));
            File.WriteAllBytes(pfx, cert.Export(X509ContentType.Pfx, password));
            File.WriteAllText(pass, password);
            File.WriteAllBytes(publicCert, cert.Export(X509ContentType.Cert));
        }
    }
}
