export const routeByLabel = {
  Home: '/',
  'Live Weather Map': '/map',
  'Multi-Radar': '/radar',
  'Satellite Data': '/satellite',
  'Lightning Data': '/lightning',
  'NWP Model Data': '/nwp',
  'AI Nowcasting': '/nowcast',
  'Storm Tracking': '/storms',
  'Forecast & Timeline': '/forecast',
  'Farmer Advisory': '/advisory',
  'Crop Management': '/crops',
  'Irrigation Guide': '/irrigation',
  'Market Prices': '/markets',
  'Livestock Care': '/livestock',
  'Alerts & Notifications': '/alerts',
  'Community Reports': '/community',
  'Expert Analysis': '/analysis',
  'Data Sources': '/sources',
  'Reports & Download': '/reports',
  Settings: '/settings',
};

export const titleByLabel = {
  Home: 'Overview',
  'Live Weather Map': 'Live Weather Map',
  'Multi-Radar': 'Radar Fusion',
  'Satellite Data': 'Satellite Analysis',
  'Lightning Data': 'Lightning Monitoring',
  'NWP Model Data': 'NWP Models',
  'AI Nowcasting': 'AI Nowcasting',
  'Storm Tracking': 'Storm Tracking',
  'Forecast & Timeline': 'Forecast & Timeline',
  'Farmer Advisory': 'Farmer Advisory',
  'Crop Management': 'Crop Management',
  'Irrigation Guide': 'Irrigation Guide',
  'Market Prices': 'Market Prices',
  'Livestock Care': 'Livestock Care',
  'Alerts & Notifications': 'Alerts and Notifications',
  'Community Reports': 'Community Reports',
  'Expert Analysis': 'Expert Analysis',
  'Data Sources': 'Data Sources',
  'Reports & Download': 'Reports and Downloads',
  Settings: 'Settings',
};

const labelByRoute = Object.fromEntries(Object.entries(routeByLabel).map(([label, path]) => [path, label]));

export function getActiveLabel(pathname) {
  const path = pathname.replace(/\/$/, '') || '/';
  return labelByRoute[path] || 'Not Found';
}
