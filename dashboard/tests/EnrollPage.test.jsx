import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import EnrollPage from '../src/pages/EnrollPage';
import { setupUser, renderWithRouter } from './setup';

// Mock the API client
vi.mock('../src/api/client', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
}));

// Mock useServerlessMode
vi.mock('../src/hooks/useServerlessMode', () => ({
  useServerlessMode: vi.fn(() => ({ serverless: false })),
}));

import api from '../src/api/client';
import { useServerlessMode } from '../src/hooks/useServerlessMode';

// Mock URL.createObjectURL and revokeObjectURL
const mockCreateObjectURL = vi.fn(() => 'blob:test-url');
const mockRevokeObjectURL = vi.fn();
Object.defineProperty(URL, 'createObjectURL', { value: mockCreateObjectURL });
Object.defineProperty(URL, 'revokeObjectURL', { value: mockRevokeObjectURL });

const mockDevice = {
  id: 'dev-001',
  hostname: 'TEST-LAPTOP-001',
  owner_name: 'Test Owner',
  status: 'active',
  api_key: 'test-api-key-12345',
};

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  setupUser('super-admin');
  useServerlessMode.mockReturnValue({ serverless: false });
  api.post.mockResolvedValue({ data: mockDevice });
  api.get.mockResolvedValue({ data: new Blob(['fake-zip'], { type: 'application/zip' }) });

  // Reset URL mocks
  mockCreateObjectURL.mockClear();
  mockRevokeObjectURL.mockClear();
});

describe('EnrollPage', () => {
  describe('Enrollment form', () => {
    it('renders the enrollment form with hostname and owner fields', () => {
      renderWithRouter(<EnrollPage />);
      expect(screen.getByText('Enroll a Device')).toBeTruthy();
      expect(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001')).toBeTruthy();
      expect(screen.getByPlaceholderText('e.g. John Doe')).toBeTruthy();
    });

    it('has a back to devices button', () => {
      renderWithRouter(<EnrollPage />);
      expect(screen.getByText('Back to Devices')).toBeTruthy();
    });

    it('submits the form and calls POST /devices', async () => {
      renderWithRouter(<EnrollPage />);
      const hostnameInput = screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001');
      const ownerInput = screen.getByPlaceholderText('e.g. John Doe');

      fireEvent.change(hostnameInput, { target: { value: 'NEW-DEVICE-001' } });
      fireEvent.change(ownerInput, { target: { value: 'Jane Doe' } });
      fireEvent.click(screen.getByText('Enroll Device'));

      await waitFor(() => {
        expect(api.post).toHaveBeenCalledWith('/devices', {
          hostname: 'NEW-DEVICE-001',
          owner_name: 'Jane Doe',
        });
      });
    });

    it('shows error toast when enrollment fails', async () => {
      api.post.mockRejectedValue({
        response: { data: { error: 'Hostname already exists' } },
      });
      renderWithRouter(<EnrollPage />);
      fireEvent.change(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001'), {
        target: { value: 'DUP-001' },
      });
      fireEvent.change(screen.getByPlaceholderText('e.g. John Doe'), {
        target: { value: 'Jane' },
      });
      fireEvent.click(screen.getByText('Enroll Device'));

      await waitFor(() => {
        expect(api.post).toHaveBeenCalled();
      });
    });
  });

  describe('Enrollment success view', () => {
    async function enrollDevice() {
      renderWithRouter(<EnrollPage />);
      fireEvent.change(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001'), {
        target: { value: 'TEST-LAPTOP-001' },
      });
      fireEvent.change(screen.getByPlaceholderText('e.g. John Doe'), {
        target: { value: 'Test Owner' },
      });
      fireEvent.click(screen.getByText('Enroll Device'));
      await waitFor(() => {
        expect(screen.getByText('Device Enrolled')).toBeTruthy();
      });
    }

    it('shows device details after successful enrollment', async () => {
      await enrollDevice();
      expect(screen.getByText('TEST-LAPTOP-001')).toBeTruthy();
      expect(screen.getByText('Test Owner')).toBeTruthy();
      expect(screen.getByText('dev-001')).toBeTruthy();
    });

    it('shows the API key with copy button', async () => {
      await enrollDevice();
      expect(screen.getByText('test-api-key-12345')).toBeTruthy();
      expect(screen.getByText('Copy')).toBeTruthy();
    });

    it('shows download config button', async () => {
      await enrollDevice();
      expect(screen.getByText('Config JSON')).toBeTruthy();
    });

    it('shows download setup script button', async () => {
      await enrollDevice();
      expect(screen.getByText('Setup Script')).toBeTruthy();
    });

    it('shows one-click installer button (non-serverless)', async () => {
      await enrollDevice();
      expect(screen.getByText('Download Windows Installer (.exe)')).toBeTruthy();
    });

    it('shows ZIP installer options (Windows + Linux)', async () => {
      await enrollDevice();
      expect(screen.getByText('Windows ZIP')).toBeTruthy();
      expect(screen.getByText('Linux ZIP')).toBeTruthy();
    });

    it('explains why Windows installers are unavailable and disables the wizard', async () => {
      // A Linux-hosted server usually has no lockdown-installer.exe and no
      // makensis; the page must say so instead of letting the click 503 (S209).
      api.get.mockImplementation((url) => {
        if (url === '/installer/agent-version') {
          return Promise.resolve({
            data: {
              installer_available: false,
              nsis_available: false,
              windows_installer_ready: false,
              installer_unavailable_reason:
                'lockdown-installer.exe is not staged in the server agent binaries directory; makensis (NSIS) is not installed on this server',
            },
          });
        }
        return Promise.resolve({ data: new Blob(['fake-zip'], { type: 'application/zip' }) });
      });

      await enrollDevice();

      expect(screen.getByText('Windows installers unavailable on this server')).toBeTruthy();
      expect(screen.getByText(/lockdown-installer\.exe is not staged/)).toBeTruthy();
      // The remedy names the build command, so the operator is not stuck.
      expect(screen.getByText(/agent\/build\.ps1/)).toBeTruthy();

      const wizard = screen.getByText('Download Windows Installer (.exe)').closest('button');
      expect(wizard.disabled).toBe(true);
    });

    it('leaves the wizard enabled when the probe fails (unknown is not "unavailable")', async () => {
      api.get.mockImplementation((url) => {
        if (url === '/installer/agent-version') return Promise.reject(new Error('probe failed'));
        return Promise.resolve({ data: new Blob(['fake-zip'], { type: 'application/zip' }) });
      });

      await enrollDevice();

      expect(screen.queryByText('Windows installers unavailable on this server')).toBeNull();
      const wizard = screen.getByText('Download Windows Installer (.exe)').closest('button');
      expect(wizard.disabled).toBe(false);
    });

    it('shows View Device Details and Enroll Another buttons', async () => {
      await enrollDevice();
      expect(screen.getByText('View Device Details')).toBeTruthy();
      expect(screen.getByText('Enroll Another Device')).toBeTruthy();
    });
  });

  describe('Serverless mode', () => {
    it('shows the serverless install.ps1 download in serverless mode', async () => {
      useServerlessMode.mockReturnValue({ serverless: true });
      renderWithRouter(<EnrollPage />);
      fireEvent.change(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001'), {
        target: { value: 'TEST-001' },
      });
      fireEvent.change(screen.getByPlaceholderText('e.g. John Doe'), {
        target: { value: 'Owner' },
      });
      fireEvent.click(screen.getByText('Enroll Device'));

      await waitFor(() => {
        expect(screen.getByText('Device Enrolled')).toBeTruthy();
      });

      // Serverless serves install.ps1 (not .exe/.zip) — show that button
      expect(screen.getByText('Download Install Script (.ps1)')).toBeTruthy();
      expect(screen.queryByText('Download Windows Installer (.exe)')).toBeNull();
      expect(screen.queryByText('Installer downloads unavailable')).toBeNull();
    });

    // S374: a second download re-keys the device and orphans an already-installed agent, which
    // then 401s forever while the console shows "no model, never checks in". The server refuses
    // with 409; the UI must turn that into a deliberate decision, not a toast.
    it('offers a deliberate re-key when the device is already checking in', async () => {
      useServerlessMode.mockReturnValue({ serverless: true });
      api.get.mockImplementation((url) => {
        if (url === '/installer/agent-version') return Promise.resolve({ data: {} });
        if (url === '/installer/dev-001') {
          return Promise.reject({
            response: {
              status: 409,
              data: { error: 'TEST-001 is checking in. Use ?force=1 if you are re-installing.' },
            },
          });
        }
        return Promise.resolve({ data: [] });
      });

      renderWithRouter(<EnrollPage />);
      fireEvent.change(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001'), {
        target: { value: 'TEST-001' },
      });
      fireEvent.change(screen.getByPlaceholderText('e.g. John Doe'), {
        target: { value: 'Owner' },
      });
      fireEvent.click(screen.getByText('Enroll Device'));
      await waitFor(() => expect(screen.getByText('Download Install Script (.ps1)')).toBeTruthy());

      fireEvent.click(screen.getByText('Download Install Script (.ps1)'));

      await waitFor(() => {
        expect(screen.getByText(/is checking in/i)).toBeTruthy();
      });
      expect(screen.getByText('Re-key anyway and download')).toBeTruthy();
      expect(screen.getByText('Cancel')).toBeTruthy();
    });

    it('states the key-rotation consequence before the first download', async () => {
      useServerlessMode.mockReturnValue({ serverless: true });
      renderWithRouter(<EnrollPage />);
      fireEvent.change(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001'), {
        target: { value: 'TEST-002' },
      });
      fireEvent.change(screen.getByPlaceholderText('e.g. John Doe'), {
        target: { value: 'Owner' },
      });
      fireEvent.click(screen.getByText('Enroll Device'));

      await waitFor(() => expect(screen.getByText('Download Install Script (.ps1)')).toBeTruthy());
      expect(screen.getByText(/orphans it/i)).toBeTruthy();
      expect(screen.getByText(/Download once, run it/i)).toBeTruthy();
    });
  });

  describe('Download functionality', () => {
    it('triggers blob download when Config JSON button is clicked', async () => {
      await renderWithRouter(<EnrollPage />);
      fireEvent.change(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001'), {
        target: { value: 'TEST-LAPTOP-001' },
      });
      fireEvent.change(screen.getByPlaceholderText('e.g. John Doe'), {
        target: { value: 'Test Owner' },
      });
      fireEvent.click(screen.getByText('Enroll Device'));

      await waitFor(() => {
        expect(screen.getByText('Config JSON')).toBeTruthy();
      });

      // Click the config download button
      fireEvent.click(screen.getByText('Config JSON'));

      // Should have created a blob URL
      await waitFor(() => {
        expect(mockCreateObjectURL).toHaveBeenCalled();
      });
    });

    it('calls API when ZIP installer button is clicked', async () => {
      renderWithRouter(<EnrollPage />);
      fireEvent.change(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001'), {
        target: { value: 'TEST-LAPTOP-001' },
      });
      fireEvent.change(screen.getByPlaceholderText('e.g. John Doe'), {
        target: { value: 'Test Owner' },
      });
      fireEvent.click(screen.getByText('Enroll Device'));

      await waitFor(() => {
        expect(screen.getByText('Windows ZIP')).toBeTruthy();
      });

      fireEvent.click(screen.getByText('Windows ZIP'));

      await waitFor(() => {
        expect(api.get).toHaveBeenCalledWith(
          '/installer/dev-001?platform=win',
          { responseType: 'blob' }
        );
      });
    });

    it('calls API when one-click installer button is clicked', async () => {
      renderWithRouter(<EnrollPage />);
      fireEvent.change(screen.getByPlaceholderText('e.g. AGENT-LAPTOP-001'), {
        target: { value: 'TEST-LAPTOP-001' },
      });
      fireEvent.change(screen.getByPlaceholderText('e.g. John Doe'), {
        target: { value: 'Test Owner' },
      });
      fireEvent.click(screen.getByText('Enroll Device'));

      await waitFor(() => {
        expect(screen.getByText('Download Windows Installer (.exe)')).toBeTruthy();
      });

      fireEvent.click(screen.getByText('Download Windows Installer (.exe)'));

      await waitFor(() => {
        expect(api.get).toHaveBeenCalledWith(
          '/installer/dev-001/nsis',
          { responseType: 'blob' }
        );
      });
    });
  });
});
