// Form to change name, bio and city. Shown on the profile page after "Edit profile".
"use client";

import { Check, X } from "lucide-react";
import { FormEvent, useState } from "react";
import Button from "@/components/Button";
import ErrorMessage from "@/components/ErrorMessage";
import TextArea from "@/components/TextArea";
import TextInput from "@/components/TextInput";
import { Profile, updateProfile } from "@/lib/api";

type Props = {
  profile: Profile;
  onSaved: (updated: Profile) => void;
  onCancel: () => void;
};

export default function EditProfileForm({ profile, onSaved, onCancel }: Props) {
  // Start with the current values (null bio/city → empty box)
  const [name, setName] = useState(profile.name);
  const [bio, setBio] = useState(profile.bio ?? "");
  const [city, setCity] = useState(profile.city ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      // Empty bio/city are sent as "" and the backend clears them
      onSaved(await updateProfile({ name, bio, city }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile");
      setSaving(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      {/* "edit-name", not "name": the sign-up page's Name box may still be in memory (cacheComponents) */}
      <TextInput id="edit-name" label="Name" value={name} onChange={setName} autoComplete="name" maxLength={100} />
      <TextArea id="bio" label="Bio" value={bio} onChange={setBio} maxLength={160} />
      <TextInput
        id="city"
        label="City"
        value={city}
        onChange={setCity}
        autoComplete="address-level2"
        required={false}
        maxLength={60}
      />
      <ErrorMessage message={error} />
      <div className="flex gap-2">
        <Button type="submit" icon={Check} disabled={saving}>
          {saving ? "Saving..." : "Save"}
        </Button>
        <Button variant="secondary" icon={X} onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
