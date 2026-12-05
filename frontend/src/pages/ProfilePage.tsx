import { useEffect, useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";
import { fetchMyProfile, updateMyProfile } from "../lib/api";
import type { UserProfile } from "../types";

export function ProfilePage() {
  const { accessToken } = useAuth();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [username, setUsername] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) return;
    let active = true;
    setLoading(true);
    fetchMyProfile(accessToken)
      .then((data) => {
        if (!active) return;
        setProfile(data);
        setUsername(data.username);
        setAvatarUrl(data.avatar_url ?? "");
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load profile.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [accessToken]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!accessToken) return;
    setError(null);
    setSuccess(null);
    setSaving(true);

    try {
      const updated = await updateMyProfile(accessToken, {
        username: username.trim(),
        avatar_url: avatarUrl.trim() === "" ? null : avatarUrl.trim(),
      });
      setProfile(updated);
      setUsername(updated.username);
      setAvatarUrl(updated.avatar_url ?? "");
      setSuccess("Profile updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update profile.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <p className="text-sm text-slate-400">Loading profile...</p>;
  }

  return (
    <div className="max-w-xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Your Profile</h1>
        <p className="mt-1 text-sm text-slate-400">
          Manage your public username and avatar across SyncSpace workspaces.
        </p>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}
      {success && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-300">
          {success}
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="space-y-5 rounded-xl border border-slate-800 bg-slate-900 p-6"
      >
        <div className="flex items-center gap-4">
          {avatarUrl ? (
            <img
              src={avatarUrl}
              alt={username || "User avatar"}
              className="h-14 w-14 rounded-full border border-slate-700 object-cover"
            />
          ) : (
            <div className="flex h-14 w-14 items-center justify-center rounded-full border border-slate-700 bg-slate-800 text-lg font-semibold text-emerald-400">
              {(username || profile?.email || "?").slice(0, 2).toUpperCase()}
            </div>
          )}
          <div>
            <p className="text-sm font-medium text-white">
              {profile?.username ?? "Member"}
            </p>
            <p className="text-xs text-slate-400">{profile?.email}</p>
          </div>
        </div>

        <div>
          <label htmlFor="profile-username" className="block text-sm font-medium text-slate-300">
            Username
          </label>
          <input
            id="profile-username"
            type="text"
            required
            minLength={3}
            maxLength={30}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
          />
          <p className="mt-1 text-xs text-slate-500">
            3-30 characters: letters, numbers, underscores, or hyphens.
          </p>
        </div>

        <div>
          <label htmlFor="profile-avatar" className="block text-sm font-medium text-slate-300">
            Avatar URL
          </label>
          <input
            id="profile-avatar"
            type="url"
            value={avatarUrl}
            onChange={(e) => setAvatarUrl(e.target.value)}
            placeholder="https://example.com/avatar.png"
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
          />
        </div>

        <button
          type="submit"
          disabled={saving}
          className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
        >
          {saving ? "Saving..." : "Save changes"}
        </button>
      </form>
    </div>
  );
}
