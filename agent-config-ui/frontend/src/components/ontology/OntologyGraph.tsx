import { useEffect, useRef, useState } from 'react';
import * as d3 from 'd3';
import { ontologyApi } from '../../api/client';
import { useConfigStore } from '../../stores/configStore';
import type { GraphNode, GraphEdge, GraphData } from '../../types';

const COLORS: Record<number, string> = {
  0: '#6366f1', // selected/center
  1: '#8b5cf6', // parent
  2: '#06b6d4', // child
  3: '#22c55e', // related via property
};

const EDGE_COLORS: Record<string, string> = {
  subclass: '#8b5cf6',
  property: '#22c55e',
  disjoint: '#ef4444',
};

export function OntologyGraph({
  classUri,
  onNodeClick,
}: {
  classUri: string | null;
  onNodeClick: (uri: string) => void;
}) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [loading, setLoading] = useState(false);
  const addSelectedClass = useConfigStore((s) => s.addSelectedClass);

  // Fetch graph data when classUri changes
  useEffect(() => {
    if (!classUri) {
      setGraphData(null);
      return;
    }
    setLoading(true);
    ontologyApi.getGraph(classUri, 2).then((data) => {
      setGraphData(data);
      setLoading(false);
    }).catch(() => setLoading(false));
  }, [classUri]);

  // Render D3 force graph
  useEffect(() => {
    if (!svgRef.current || !graphData || graphData.nodes.length === 0) return;

    const svg = d3.select(svgRef.current);
    svg.selectAll('*').remove();

    const width = svgRef.current.clientWidth;
    const height = svgRef.current.clientHeight;

    // Create zoom container
    const g = svg.append('g');
    const zoom = d3.zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.3, 4])
      .on('zoom', (event) => g.attr('transform', event.transform));
    svg.call(zoom);

    // Arrow markers for edges
    svg.append('defs').selectAll('marker')
      .data(['subclass', 'property', 'disjoint'])
      .enter().append('marker')
      .attr('id', (d) => `arrow-${d}`)
      .attr('viewBox', '0 -5 10 10')
      .attr('refX', 28)
      .attr('refY', 0)
      .attr('markerWidth', 6)
      .attr('markerHeight', 6)
      .attr('orient', 'auto')
      .append('path')
      .attr('fill', (d) => EDGE_COLORS[d] || '#666')
      .attr('d', 'M0,-5L10,0L0,5');

    // Build simulation data — filter out any orphan edges whose
    // source or target don't exist in the node set (safety net for
    // backend depth-truncation or cross-module references).
    const nodes: GraphNode[] = graphData.nodes.map((n) => ({ ...n }));
    const nodeIds = new Set(nodes.map((n) => n.id));
    const edges: GraphEdge[] = graphData.edges
      .map((e) => ({ ...e }))
      .filter((e) => {
        const src = typeof e.source === 'string' ? e.source : (e.source as GraphNode).id;
        const tgt = typeof e.target === 'string' ? e.target : (e.target as GraphNode).id;
        return nodeIds.has(src) && nodeIds.has(tgt);
      });

    const simulation = d3.forceSimulation(nodes as d3.SimulationNodeDatum[])
      .force('link', d3.forceLink(edges as d3.SimulationLinkDatum<d3.SimulationNodeDatum>[])
        .id((d: any) => d.id)
        .distance(140))
      .force('charge', d3.forceManyBody().strength(-400))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force('collision', d3.forceCollide(40));

    // Draw edges
    const link = g.append('g')
      .selectAll('line')
      .data(edges)
      .enter().append('line')
      .attr('stroke', (d) => EDGE_COLORS[d.type] || '#444')
      .attr('stroke-width', 1.5)
      .attr('stroke-opacity', 0.6)
      .attr('marker-end', (d) => `url(#arrow-${d.type})`);

    // Edge labels
    const linkLabel = g.append('g')
      .selectAll('text')
      .data(edges)
      .enter().append('text')
      .attr('fill', '#6b7280')
      .attr('font-size', 9)
      .attr('text-anchor', 'middle')
      .text((d) => d.label);

    // Draw nodes
    const node = g.append('g')
      .selectAll('g')
      .data(nodes)
      .enter().append('g')
      .attr('cursor', 'pointer')
      .call(d3.drag<SVGGElement, GraphNode>()
        .on('start', (event, d: any) => {
          if (!event.active) simulation.alphaTarget(0.3).restart();
          d.fx = d.x;
          d.fy = d.y;
        })
        .on('drag', (event, d: any) => {
          d.fx = event.x;
          d.fy = event.y;
        })
        .on('end', (event, d: any) => {
          if (!event.active) simulation.alphaTarget(0);
          d.fx = null;
          d.fy = null;
        }) as any);

    // Node circles
    node.append('circle')
      .attr('r', (d) => d.group === 0 ? 20 : 14)
      .attr('fill', (d) => COLORS[d.group] || '#6366f1')
      .attr('stroke', '#1c1f2e')
      .attr('stroke-width', 2)
      .attr('opacity', 0.9);

    // Node labels
    node.append('text')
      .attr('dy', (d) => d.group === 0 ? 32 : 26)
      .attr('text-anchor', 'middle')
      .attr('fill', '#e8eaf0')
      .attr('font-size', (d) => d.group === 0 ? 12 : 10)
      .attr('font-weight', (d) => d.group === 0 ? 600 : 400)
      .text((d) => d.label.length > 20 ? d.label.slice(0, 18) + '...' : d.label);

    // Click handler
    node.on('click', (_event, d) => {
      if (d.uri) onNodeClick(d.uri);
    });

    // Double-click to add to selection
    node.on('dblclick', (_event, d) => {
      if (d.uri) {
        ontologyApi.getClass(d.uri).then((cls) => {
          addSelectedClass(cls);
        });
      }
    });

    // Hover effects
    node.on('mouseenter', function () {
      d3.select(this).select('circle').transition().duration(150).attr('stroke', '#6366f1').attr('stroke-width', 3);
    }).on('mouseleave', function () {
      d3.select(this).select('circle').transition().duration(150).attr('stroke', '#1c1f2e').attr('stroke-width', 2);
    });

    // Tick
    simulation.on('tick', () => {
      link
        .attr('x1', (d: any) => d.source.x)
        .attr('y1', (d: any) => d.source.y)
        .attr('x2', (d: any) => d.target.x)
        .attr('y2', (d: any) => d.target.y);

      linkLabel
        .attr('x', (d: any) => (d.source.x + d.target.x) / 2)
        .attr('y', (d: any) => (d.source.y + d.target.y) / 2);

      node.attr('transform', (d: any) => `translate(${d.x},${d.y})`);
    });

    return () => { simulation.stop(); };
  }, [graphData, onNodeClick, addSelectedClass]);

  if (!classUri) {
    return (
      <div className="graph-placeholder">
        <div className="icon">{'\u2B22'}</div>
        <div>Select a class to view its relationship graph</div>
        <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
          Click a node to view details &bull; Double-click to add to selection
        </div>
      </div>
    );
  }

  if (loading) {
    return <div className="loading"><span className="spinner" /> Loading graph...</div>;
  }

  return (
    <div className="graph-container">
      <svg ref={svgRef} />
      <div style={{
        position: 'absolute', bottom: 12, left: 12,
        display: 'flex', gap: 12, fontSize: 10, color: 'var(--text-muted)',
      }}>
        <span><span style={{ color: COLORS[0] }}>&#x25CF;</span> Selected</span>
        <span><span style={{ color: COLORS[1] }}>&#x25CF;</span> Parent</span>
        <span><span style={{ color: COLORS[2] }}>&#x25CF;</span> Child</span>
        <span><span style={{ color: COLORS[3] }}>&#x25CF;</span> Related</span>
      </div>
    </div>
  );
}
