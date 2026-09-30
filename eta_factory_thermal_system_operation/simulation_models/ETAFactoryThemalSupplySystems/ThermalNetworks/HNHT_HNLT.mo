within ETAFactoryThemalSupplySystems.ThermalNetworks;
model HNHT_HNLT
    extends ThermalSystemsControlLib.BaseClasses.Icons.Systems_Icon;
  input Interfaces.hnhtHnltLinkageControl controlAutomatic annotation (Placement(transformation(extent={{-10,100},{10,120}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNHT_consumer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,-70},{-90,-50}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNHT_consumer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,50},{-90,70}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_producer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,90},{110,110}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_producer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,-110},{110,-90}})));
  ETAFactoryThemalSupplySystems.Systems.HNHT_HNLT.HeatExchanger1System HeatExchanger1System(redeclare package Medium1 = Medium, redeclare package Medium2 = Medium)
                                                                                            annotation (Placement(transformation(extent={{40,-12},{60,8}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe8(
    redeclare package Medium = Medium,
    length=30,
    diameter=0.04,
    n_Bending=5) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={70,50})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe1(
    redeclare package Medium = Medium,
    length=30,
    diameter=0.04,
    n_Bending=5) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={70,-70})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe2(
    redeclare package Medium = Medium,
    length=5,
    diameter=0.04,
    n_Bending=5) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=90,
        origin={30,-70})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe3(
    length=5,
    diameter=0.04,
    n_Bending=5,
    redeclare package Medium = Medium)
                 annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={30,50})));
  ETAFactoryThemalSupplySystems.Systems.HNHT_HNLT.HeatPump1System HeatPump1System(redeclare package Medium1 = Medium, redeclare package Medium2 = Medium)
                                                                                  annotation (Placement(transformation(extent={{-40,-10},{-60,10}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_a_HNLT_consumer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,50},{110,70}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_b_HNLT_consumer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{90,-70},{110,-50}})));
  Modelica.Fluid.Interfaces.FluidPort_b port_HNHT_producer_feed(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,90},{-90,110}})));
  Modelica.Fluid.Interfaces.FluidPort_a port_HNHT_producer_return(redeclare package Medium = Medium) annotation (Placement(transformation(extent={{-110,-110},{-90,-90}})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe4(
    redeclare package Medium = Medium,
    length=10,
    diameter=0.04,
    n_Bending=5) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=270,
        origin={-10,30})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe5(
    redeclare package Medium = Medium,
    length=10,
    diameter=0.04,
    n_Bending=5) annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={-10,-30})));
  replaceable package Medium = Modelica.Media.Water.ConstantPropertyLiquidWater annotation (choicesAllMatching=true);
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe6(
    length=10,
    diameter=0.04,
    n_Bending=5,
    redeclare package Medium = Medium)
                 annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=90,
        origin={-72,-110})));
  ThermalSystemsControlLib.Components.Pipes.PhysicalModels.Pipe pipe9(
    length=10,
    diameter=0.04,
    n_Bending=5,
    redeclare package Medium = Medium)
                 annotation (Placement(transformation(
        extent={{-10,10},{10,-10}},
        rotation=270,
        origin={-78,110})));
equation
  HeatExchanger1System.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_HeatExchanger1;
  HeatExchanger1System.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission_HNHT and controlAutomatic.bAlgorithmPermission_HNLT;
  HeatExchanger1System.fSetPointAutomatic = controlAutomatic.fFeedTemperature_HNLT_Heating;

  HeatPump1System.bSetStatusOnAutomatic = controlAutomatic.bSetStatusOn_HeatPump;
  HeatPump1System.bAlgorithmPermission = controlAutomatic.bAlgorithmPermission_HNHT and controlAutomatic.bAlgorithmPermission_HNLT;
  HeatPump1System.fSetPointAutomatic = 65 + 273.15; // hard set point (see SPS-Code)to get right preliminary flow temperature of heatpump
  connect(HeatExchanger1System.port_b2, pipe8.port_a) annotation (Line(points={{60,8},{60,60}},       color={0,127,255}));
  connect(pipe8.port_b, port_b_HNLT_producer_feed) annotation (Line(points={{80,60},{80,100},{100,100}}, color={0,127,255}));
  connect(HeatExchanger1System.port_a2, pipe1.port_b) annotation (Line(points={{60,-12},{60,-60}},        color={0,127,255}));
  connect(pipe1.port_a, port_a_HNLT_producer_return) annotation (Line(points={{80,-60},{80,-100},{100,-100}}, color={0,127,255}));
  connect(pipe3.port_b, HeatExchanger1System.port_a1) annotation (Line(points={{40,60},{56,60},{56,8}},color={0,127,255}));
  connect(pipe2.port_a, HeatExchanger1System.port_b1) annotation (Line(points={{40,-60},{56,-60},{56,-12}},color={0,127,255}));
  connect(pipe2.port_b, port_b_HNHT_consumer_return) annotation (Line(points={{20,-60},{-100,-60}}, color={0,127,255}));
  connect(HeatPump1System.port_a1, pipe4.port_b) annotation (Line(points={{-56,10},{-56,20},{-20,20}}, color={0,127,255}));
  connect(pipe4.port_a, port_a_HNLT_consumer_feed) annotation (Line(points={{-1.77636e-15,20},{100,20},{100,60}}, color={0,127,255}));
  connect(HeatPump1System.port_b1, pipe5.port_a) annotation (Line(points={{-56,-10},{-56,-20},{-20,-20}}, color={0,127,255}));
  connect(pipe5.port_b, port_b_HNLT_consumer_return) annotation (Line(points={{0,-20},{100,-20},{100,-60}}, color={0,127,255}));
  connect(port_HNHT_producer_return, pipe6.port_a) annotation (Line(points={{-100,-100},{-82,-100}}, color={0,127,255}));
  connect(pipe6.port_b, HeatPump1System.port_a2) annotation (Line(points={{-62,-100},{-60,-100},{-60,-10}}, color={0,127,255}));
  connect(port_HNHT_producer_feed, pipe9.port_b) annotation (Line(points={{-100,100},{-88,100}}, color={0,127,255}));
  connect(pipe9.port_a, HeatPump1System.port_b2) annotation (Line(points={{-68,100},{-60,100},{-60,10}}, color={0,127,255}));
  connect(pipe3.port_a, port_a_HNHT_consumer_feed) annotation (Line(points={{20,60},{-100,60}}, color={0,127,255}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end HNHT_HNLT;
