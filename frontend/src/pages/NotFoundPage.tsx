import { Link } from "react-router";

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <p className="text-4xl font-bold text-white">404</p>
      <p className="mt-2 text-muted">Halaman tidak ditemukan.</p>
      <Link to="/" className="mt-6 inline-block text-primary hover:underline">
        Kembali ke Dashboard
      </Link>
    </div>
  );
}
