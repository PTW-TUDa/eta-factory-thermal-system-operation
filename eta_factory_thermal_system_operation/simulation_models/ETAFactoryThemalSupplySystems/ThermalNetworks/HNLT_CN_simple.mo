within ETAFactoryThemalSupplySystems.ThermalNetworks;
model HNLT_CN_simple
    extends ThermalSystemsControlLib.BaseClasses.Icons.Systems_Icon;
  input Interfaces.hnltCnLinkageControl   controlAutomatic annotation (Placement(transformation(extent={{-10,100},{10,120}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_producer_feed(redeclare package Medium = Medium)                                           annotation (Placement(transformation(extent={{-110,90},{-90,110}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_producer_return(redeclare package Medium = Medium)                                           annotation (Placement(transformation(extent={{-110,-110},{-90,-90}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe4(
    length=1,
    diameter=0.025,
    n_Bending=8,
    redeclare package Medium = Medium)
                 annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={-70,90})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe7(
    redeclare package Medium = Medium,
    length=3,
    diameter=0.025,
    n_Bending=8) annotation (Placement(transformation(
        extent={{10,10},{-10,-10}},
        rotation=90,
        origin={-76,-90})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_consumer_feed(redeclare package Medium = Medium)                                           annotation (Placement(transformation(extent={{-110,50},{-90,70}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_consumer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,-70},{-90,-50}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe9(
    redeclare package Medium = Medium,
    length=1,
    diameter=0.05,
    n_Bending=6) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={-70,50})));
  input Interfaces.ambientState ambientState annotation (Placement(transformation(extent={{-10,-120},{10,-100}})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_UnderfloorHeating annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-60,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_InnerCapillaryTubeMats annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={50,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_UnderfloorHeating "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-24,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_InnerCapillaryTubeMats annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={86,-120})));
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow UnderfloorHeating(
    redeclare package Medium = Medium,
    V_int=0.005)                         annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={-20,-2})));
  ThermalSystemsControlLib.Components.Consumer.IdealConsumerSystem_DefinedMassFlow InnerCapillaryTubeMats(
    redeclare package Medium = Medium,
    V_int=0.005)                         annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={22,-2})));
  Modelica.Blocks.Math.Gain m3h_to_kgs1(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={-24,-68})));
  Modelica.Blocks.Math.Gain m3h_to_kgs2(k=1/3.6) annotation (Placement(transformation(
        extent={{-4,-4},{4,4}},
        rotation=90,
        origin={86,-66})));
  replaceable package Medium = Modelica.Media.Water.ConstantPropertyLiquidWater annotation (choicesAllMatching=true);
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe1(
    redeclare package Medium = Medium,
    length=1,
    diameter=0.05,
    n_Bending=6) annotation (Placement(transformation(
        extent={{10,-10},{-10,10}},
        rotation=90,
        origin={-80,-50})));
  parameter Modelica.Media.Interfaces.Types.Temperature T_start_HNLT=293.15 "Start value of volume temperature";
equation


  connect(pipe4.port_b, port_b_HNLT_producer_feed) annotation (Line(points={{-80,100},{-100,100}}, color={0,127,255}));
  connect(pipe7.port_a, port_a_HNLT_producer_return) annotation (Line(points={{-86,-100},{-100,-100}},         color={0,127,255}));
  connect(pipe9.port_a, port_a_HNLT_consumer_feed) annotation (Line(points={{-80,60},{-100,60}}, color={0,127,255}));
  connect(m3h_to_kgs1.u, fVolumeFlowRate_UnderfloorHeating) annotation (Line(points={{-24,-72.8},{-24,-120}}, color={0,0,127}));
  connect(fVolumeFlowRate_InnerCapillaryTubeMats, m3h_to_kgs2.u) annotation (Line(points={{86,-120},{86,-70.8}}, color={0,0,127}));
  connect(pipe1.port_b, port_b_HNLT_consumer_return) annotation (Line(points={{-90,-60},{-100,-60}}, color={0,127,255}));
  connect(UnderfloorHeating.port_a, pipe9.port_b) annotation (Line(points={{-20,8},{-20,60},{-60,60}},         color={0,127,255}));
  connect(InnerCapillaryTubeMats.port_a, pipe9.port_b) annotation (Line(points={{22,8},{22,60},{-60,60}}, color={0,127,255}));
  connect(UnderfloorHeating.m_flow_in, m3h_to_kgs1.y) annotation (Line(points={{-32,8},{-50,8},{-50,-16},{-24,-16},{-24,-63.6}}, color={0,0,127}));
  connect(UnderfloorHeating.Q_flow, fHeatFlowRate_UnderfloorHeating) annotation (Line(points={{-32,-2},{-60,-2},{-60,-120}}, color={0,0,127}));
  connect(InnerCapillaryTubeMats.Q_flow, fHeatFlowRate_InnerCapillaryTubeMats) annotation (Line(points={{10,-2},{0,-2},{0,-60},{50,-60},{50,-120}}, color={0,0,127}));
  connect(InnerCapillaryTubeMats.m_flow_in, m3h_to_kgs2.y) annotation (Line(points={{10,8},{86,8},{86,-61.6}}, color={0,0,127}));
  connect(pipe1.port_a, UnderfloorHeating.port_b) annotation (Line(points={{-70,-60},{-20,-60},{-20,-12}}, color={0,127,255}));
  connect(pipe1.port_a, InnerCapillaryTubeMats.port_b) annotation (Line(points={{-70,-60},{22,-60},{22,-12}}, color={0,127,255}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)),
    Documentation(info="<html>
<p>This simpliefied HNLT CN Linkage does only considered heating period, where inner capillary tube mats and underfloor heating is connected to the HNLT.</p>
</html>"));
end HNLT_CN_simple;
