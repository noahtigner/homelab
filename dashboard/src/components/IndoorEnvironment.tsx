import { useQuery } from '@tanstack/react-query';
import { Fan, Thermometer, Wind } from 'lucide-react';
import { z } from 'zod';
import { Card, CardContent } from '@/components/ui/card';

const reading = z.string();
const snapshot = z.object({
	time: z.string().datetime({ offset: true }),
	temperature: z.number().nullable(),
	mode: reading,
	humidity: reading,
	bathroom: reading,
	dryer: reading,
	office: reading,
	co2: reading,
	voc: reading,
	radon: reading,
	rooms: z.array(z.object({ room: reading, power: reading, pm: reading, filter: reading })),
});

async function getSnapshot() {
	const response = await fetch('/indoor.json', { cache: 'no-store' });
	if (!response.ok) throw new Error('Indoor readings unavailable');
	return snapshot.parse(await response.json());
}

export default function IndoorEnvironment() {
	const { data, isError } = useQuery({
		queryKey: ['indoor-environment'],
		queryFn: getSnapshot,
		refetchInterval: 60_000,
		retry: 1,
	});
	if (!data) return (
		<p className="col-span-12 text-sm text-muted-foreground">
			{isError ? 'Indoor readings unavailable' : 'Loading indoor readings…'}
		</p>
	);

	const updated = new Date(data.time);
	const stale = isError || Date.now() - updated.getTime() > 180_000;
	const base = `http://${import.meta.env.VITE_SERVER_IP}:8123/indoor-environment`;
	const cards = [
		{
			title: 'Climate', icon: Thermometer,
			rows: [
				['Nest', `${data.temperature == null ? '—' : `${data.temperature} °F`} · ${data.mode}`],
				['Nest humidity', data.humidity],
				['Bathroom humidity', data.bathroom],
				['Dehumidifier', data.dryer],
			],
		},
		{
			title: 'Office air quality', icon: Wind,
			rows: [['Temperature', data.office], ['CO₂', data.co2], ['VOCs', data.voc], ['Radon · 24h', data.radon]],
		},
	];
	return (
		<section className="col-span-12 grid grid-cols-1 gap-3 md:grid-cols-3" aria-label="Indoor environment">
			<div className="flex flex-wrap items-center justify-between gap-1 md:col-span-3">
				<a className="font-semibold hover:underline" href={`${base}/climate`} target="_blank" rel="noreferrer">Indoor environment ↗</a>
				<span className={stale ? 'text-xs text-amber-600' : 'text-xs text-muted-foreground'}>
					{stale ? 'Stale · last update' : 'Updated'} {updated.toLocaleTimeString()}
				</span>
			</div>
			{cards.map(({ title, icon: Icon, rows }) => (
				<Card key={title} size="sm">
					<CardContent className="space-y-3 text-sm">
						<h2 className="flex items-center gap-2 font-semibold"><Icon size={16} />{title}</h2>
						<dl className="space-y-2">
							{rows.map(([label, value]) => (
								<div key={label} className="flex justify-between gap-2">
									<dt className="text-muted-foreground">{label}</dt>
									<dd className="font-medium tabular-nums">{value}</dd>
								</div>
							))}
						</dl>
					</CardContent>
				</Card>
			))}
			<Card size="sm">
				<CardContent className="space-y-3 text-sm">
					<h2><a className="flex items-center gap-2 font-semibold hover:underline" href={`${base}/purifiers`} target="_blank" rel="noreferrer"><Fan size={16} />Purifiers ↗</a></h2>
					<table className="w-full text-right text-xs tabular-nums">
						<thead className="text-muted-foreground"><tr><th className="text-left">Room</th><th>Power</th><th>PM2.5</th><th>Filter left</th></tr></thead>
						<tbody>{data.rooms.map(room => (
							<tr key={room.room}>
								<th className="py-1.5 text-left font-medium">{room.room}</th>
								<td>{room.power}</td><td>{room.pm}</td>
								<td className={parseFloat(room.filter) <= 10 ? 'font-bold text-amber-600' : ''}>{room.filter}</td>
							</tr>
						))}</tbody>
					</table>
				</CardContent>
			</Card>
		</section>
	);
}
