import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import Button from '../src/components/ui/Button';
import Input from '../src/components/ui/Input';
import Select from '../src/components/ui/Select';
import StatePanel from '../src/components/ui/StatePanel';
import StatusChip from '../src/components/ui/StatusChip';
import ToggleChip from '../src/components/ui/ToggleChip';

it('renders shared control primitives with consistent semantic state', () => {
	render(
		<>
			<Button disabled variant="primary">
				Search
			</Button>
			<Input aria-label="Query" hasError />
			<Select aria-label="Format" hasError>
				<option value="commander">Commander</option>
			</Select>
			<ToggleChip onClick={() => {}} selected>
				Blue
			</ToggleChip>
			<StatusChip tone="accent">score 9.1</StatusChip>
		</>
	);

	expect(screen.getByRole('button', { name: 'Search' })).toBeDisabled();
	expect(screen.getByRole('button', { name: 'Search' })).toHaveClass('bg-primary');
	expect(screen.getByLabelText('Query')).toHaveAttribute('aria-invalid', 'true');
	expect(screen.getByLabelText('Format')).toHaveAttribute('aria-invalid', 'true');
	expect(screen.getByRole('button', { name: 'Blue' })).toHaveAttribute('aria-pressed', 'true');
	expect(screen.getByText('score 9.1')).toHaveClass('text-secondary');
});

it('renders surfaced loading and error states', () => {
	render(
		<>
			<StatePanel title="Loading usage" variant="loading">
				Fetching usage summary.
			</StatePanel>
			<StatePanel title="Unable to load usage" variant="error">
				Failed to load usage data.
			</StatePanel>
		</>
	);

	expect(screen.getByRole('status')).toHaveTextContent('Fetching usage summary.');
	expect(screen.getByRole('alert')).toHaveTextContent('Failed to load usage data.');
});
