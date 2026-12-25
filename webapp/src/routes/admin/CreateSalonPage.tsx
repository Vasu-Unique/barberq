import { useState } from 'react';
import { useNavigate } from '@tanstack/react-router';
import { Store } from 'lucide-react';
import { toast } from 'react-toastify';
import { Button, Card, Input, Textarea } from '@/components/ui';
import { useCreateSalon } from '@/hooks/useQueue';

const EMPTY_FORM = {
  salon_name: '',
  phone: '',
  address: '',
  city: '',
  description: '',
  opening_time: '09:00',
  closing_time: '19:00',
  max_queue_capacity: '50',
};

/** Shown by AdminLayout in place of the admin pages until the user has a salon. */
export function CreateSalonPage() {
  const navigate = useNavigate();
  const createSalonMutation = useCreateSalon();
  const [form, setForm] = useState(EMPTY_FORM);

  const field = (name: keyof typeof EMPTY_FORM) => ({
    name,
    value: form[name],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setForm((prev) => ({ ...prev, [name]: e.target.value })),
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const salon_name = form.salon_name.trim();
    const phone = form.phone.trim();
    const address = form.address.trim();
    const city = form.city.trim();
    if (!salon_name || !phone || !address || !city) {
      toast.warning('Please fill in the salon name, phone, address, and city.');
      return;
    }
    if (form.opening_time === form.closing_time) {
      toast.warning('Opening and closing times must be different.');
      return;
    }

    try {
      await createSalonMutation.mutateAsync({
        salon_name,
        phone,
        address,
        city,
        description: form.description.trim() || undefined,
        opening_time: `${form.opening_time}:00`,
        closing_time: `${form.closing_time}:00`,
        max_queue_capacity: Number(form.max_queue_capacity),
      });
      // Customers can't join until there is a service to pick
      navigate({ to: '/admin/services' });
    } catch {
      // handled in mutation
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="border-b border-mist pb-5">
        <div className="h-11 w-11 rounded-xl bg-primary-600 text-white flex items-center justify-center mb-3">
          <Store className="h-5 w-5" />
        </div>
        <h1 className="text-2xl sm:text-3xl font-black text-ink">Create your salon</h1>
        <p className="text-sm text-ink-soft mt-1">
          Customers will see these details. Next, you&apos;ll add the services they can choose.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card className="p-6 border-mist space-y-4">
          <h2 className="text-base font-bold text-ink">Salon details</h2>
          <div className="grid sm:grid-cols-2 gap-4">
            <Input label="Salon name" maxLength={255} required {...field('salon_name')} />
            <Input label="Phone" type="tel" maxLength={50} required {...field('phone')} />
            <Input label="Street address" required {...field('address')} />
            <Input label="City" maxLength={100} required {...field('city')} />
          </div>
          <Textarea label="Description (optional)" rows={3} {...field('description')} />
        </Card>

        <Card className="p-6 border-mist space-y-4">
          <h2 className="text-base font-bold text-ink">Hours and queue</h2>
          <div className="grid sm:grid-cols-3 gap-4">
            <Input label="Opens" type="time" required {...field('opening_time')} />
            <Input label="Closes" type="time" required {...field('closing_time')} />
            <Input
              label="Most people waiting"
              type="number"
              min={1}
              max={500}
              step={1}
              required
              {...field('max_queue_capacity')}
            />
          </div>
        </Card>

        <div className="flex justify-end">
          <Button type="submit" size="lg" loading={createSalonMutation.isPending}>
            Create salon
          </Button>
        </div>
      </form>
    </div>
  );
}
